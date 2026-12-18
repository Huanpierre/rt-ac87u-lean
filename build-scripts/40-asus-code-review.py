#!/usr/bin/env python3
"""Fixes from the review of ASUS's own code (web server, TFTP server) against every published
ASUS router CVE and for new flaws of the same kinds. Every finding was checked in the source
first; a claimed TFTP path traversal did not exist (tget/tsend already refuse '/' and '\\').

Web server (httpd):
  * Cross-site request forgery. The login cookie had no SameSite attribute, so a web page open in
    the same browser could make it call the router with the admin's session: a top-level GET to
    enable_remote_control.cgi switched on web access from the WAN (it has no referer check), and a
    cross-site form POST to jffsupload.cgi (Firefox, Safari) replaced /jffs, where Diversion's
    and the user's own scripts run as root. Fix: SameSite=Strict on the cookie (browsers then never
    send it on a request another site starts), and enable_remote_control.cgi removed (only the
    ASUS app tunnel, already removed, used it).
  * Before login: after a failed check, httpd read and discarded Content-Length bytes one at a
    time, waiting 5 s for each, so one request declaring a large body and sending nothing hung
    the single-threaded web server for days. Now it stops at the first timeout or end of input.
  * /fb_data.tgz.gz (the Feedback page's archive: system log and configuration) and other
    .gz/.tgz/.zip/.ipk/.part files under /www were served without login. Now they need it.
  * Request and nvram data used as printf formats (a stored or reflected format string):
    written with "%s" now. The ROG app's set_variables template call (strcat into a fixed buffer)
    is no longer registered; only the removed api.asp used it.
  * Missing string terminators: the URL buffer and SystemCmd (Network Tools).

TFTP server (Quantenna 5 GHz module): the module's subnets are aliases on br0, so a LAN device
can give itself one of their addresses. Uploads from them may still create files, but replace
only the files the module itself uploads (diagnostics and calibration output), never one the
router made (resolv files, firewall rule files). The Feedback archive is never served.

Quantenna 5 GHz module: its closed firmware has unpatched 2025 flaws, among them a telnet server
without a password (CVE-2025-3461). rc only ever told the module to switch it on (hidden nvram
QTNTELNETSRV=1); now it tells the module to switch it off otherwise, with the module's own
router_command.sh command.

Not built any more: wsdd2 (Windows discovery for Samba, which is gone) and the closed lld2d
(LLTD responder, already never started).

Usage: 40-asus-code-review.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
TOUCHED = []


def edit(path, old, new, what, count=1, marker=None):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    if (marker or new) in text:
        print(f"  {what}: already applied"); return
    n = text.count(old)
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    TOUCHED.append(path)
    print(f"  {what}: applied")


def resub(path, pattern, repl, what, expect):
    """Regex replace; `expect` matches on the first run, none once applied."""
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    new, n = re.subn(pattern, repl, text)
    if n == 0:
        print(f"  {what}: already applied"); return
    if n != expect:
        sys.exit(f"ERROR {what}: expected {expect} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(new)
    TOUCHED.append(path)
    print(f"  {what}: applied ({n})")


# --- httpd: cross-site request forgery -----------------------------------------------------------
edit("httpd/web.c",
     'websWrite(wp,"Set-Cookie: asus_token=%s; HttpOnly;\\r\\n",asus_token);',
     'websWrite(wp,"Set-Cookie: asus_token=%s; HttpOnly; SameSite=Strict;\\r\\n",asus_token);',
     "login cookie SameSite=Strict (web.c)")
edit("httpd/httpd.c",
     '"Set-Cookie: asus_token=%s; HttpOnly;\\r\\n",asus_token );',
     '"Set-Cookie: asus_token=%s; HttpOnly; SameSite=Strict;\\r\\n",asus_token );',
     "login cookie SameSite=Strict (httpd.c)")
edit("httpd/web.c",
     '\t{ "enable_remote_control.cgi", "text/html", no_cache_IE7, do_html_post_and_get, do_enable_remote_control_cgi, do_auth },\n',
     '\t/* lean: no enable_remote_control.cgi: one GET, with no referer check, opened the web UI to\n'
     '\t * the WAN; only the ASUS app tunnel (removed) used it */\n',
     "enable_remote_control.cgi removed")

# --- httpd: hang before login ------------------------------------------------------------------------
resub("httpd/httpd.c", r"while \(cl--\) \(void\)fgetc\(conn_fp\);",
      "while (cl-- > 0 && fgetc(conn_fp) != EOF);	/* lean: stop at a timeout (5 s) or end of input */",
      "request body drains stop at a timeout", 4)
resub("httpd/web.c", r"while \(len--\)\n(\t+)\(void\)fgetc\(stream\);",
      r"while (len-- > 0 && fgetc(stream) != EOF)	/* lean: stop at a timeout or end of input */\n\1;",
      "post body drain stops at a timeout", 1)

# --- httpd: files under /www served without login -----------------------------------------------
for pat in ("**.part.*", "**.gz", "**.tgz", "**.zip", "**.ipk"):
    edit("httpd/web.c",
         f'\t{{ "{pat}", "application/octet-stream", NULL, NULL, do_file, NULL }},\n',
         f'\t{{ "{pat}", "application/octet-stream", NULL, NULL, do_file, do_auth }},	/* lean: login needed */\n',
         f"{pat} needs login")

# --- httpd: data used as a format; unterminated strings; set_variables -------------------------
resub("httpd/web.c", r"(?<![/\w])websWrite\(wp, ?(buf|output_buf|v|result|tmp)\)",
      r'websWrite(wp, "%s", \1)', "data no longer used as a format (web.c)", 15)
resub("httpd/sysinfo.c", r"(?<![/\w])websWrite\(wp, ?result\)",
      r'websWrite(wp, "%s", result)', "data no longer used as a format (sysinfo.c)", 1)
edit("httpd/web.c",
     '\t{ "set_variables", ej_set_variables},\n',
     '\t/* lean: no set_variables (ROG app; strcat into a fixed buffer); only api.asp used it */\n',
     "set_variables no longer registered")
edit("httpd/httpd.c",
     "\t\tif(file_len > sizeof(url))\n\t\t\tfile_len = sizeof(url);\n",
     "\t\tif(file_len > sizeof(url) - 1)	/* lean: keep the terminator */\n\t\t\tfile_len = sizeof(url) - 1;\n",
     "URL buffer always terminated")
resub("httpd/web.c", r"strncpy\(SystemCmd, system_cmd, sizeof\(SystemCmd\)\);",
      "strlcpy(SystemCmd, system_cmd, sizeof(SystemCmd));", "SystemCmd always terminated", 6)

# --- tftpd: no replacing the router's own files; Feedback archive private ----------------------
edit("tftp/tftpd.c",
     '  return !strncmp (name, "settings", 8) || !strncmp (name, "syslog.log", 10);\n',
     '  return !strncmp (name, "settings", 8) || !strncmp (name, "syslog.log", 10)\n'
     '    || !strncmp (name, "fb_data", 7);	/* lean: the Feedback archive (log and settings) */\n',
     "Feedback archive never served")
edit("tftp/tftpd.c",
     "/* Function prototypes */\n",
     "/* lean: the module's subnets are aliases on br0, so any LAN device can take one of their\n"
     " * addresses. Uploads may create files, but replace only what the module itself uploads\n"
     " * (diagnostics and calibration output), never a file the router made (resolv, firewall rules) */\n"
     "static int\n"
     "lean_may_replace (const char *name)\n"
     "{\n"
     "  static const char *const own[] = { \"run_script.log\", \"diagnostics_done\", \"rxiq_samp.txt\",\n"
     "    \"bootcfg.tgz\", \"syslog.qtn\", NULL };\n"
     "  char p[256];\n"
     "  struct stat st;\n"
     "  int i;\n"
     "\n"
     "  snprintf (p, sizeof (p), \"/tmp/%s\", name);\n"
     "  if (lstat (p, &st) != 0)\n"
     "    return 1;\n"
     "  for (i = 0; own[i]; i++)\n"
     "    if (!strcmp (name, own[i]))\n"
     "      return 1;\n"
     "  return !strncmp (name, \"gain_\", 5) || (!strncmp (name, \"ant\", 3) && strstr (name, \"_gain\"));\n"
     "}\n"
     "\n"
     "/* Function prototypes */\n",
     "lean_may_replace() added", marker="lean_may_replace (const char *name)")
edit("tftp/tftpd.c",
     "\t\t\t  || lean_private (filename) || !lean_plain_name (filename)))\n",
     "\t\t\t  || lean_private (filename) || !lean_plain_name (filename)\n"
     "\t\t\t  || !lean_may_replace (filename)))\n",
     "uploads don't replace the router's files")

# --- Quantenna module: its telnet server has no password (CVE-2025-3461) -------------------------
edit("rc/qtn_monitor.c",
     '\tif(nvram_get_int("QTNTELNETSRV") == 1 && sw_mode() == SW_MODE_ROUTER){\n'
     '\t\tdbG("[QTNT] enable telnet server\\n");\n'
     '\t\tqcsapi_wifi_run_script("router_command.sh", "enable_telnet_srv 1");\n'
     '\t}\n',
     '\tif(nvram_get_int("QTNTELNETSRV") == 1 && sw_mode() == SW_MODE_ROUTER){\n'
     '\t\tdbG("[QTNT] enable telnet server\\n");\n'
     '\t\tqcsapi_wifi_run_script("router_command.sh", "enable_telnet_srv 1");\n'
     '\t}\n'
     '\telse {\n'
     '\t\t/* lean: the module\'s telnet has no password (CVE-2025-3461, unpatched): make sure it is\n'
     '\t\t * off, with the module firmware\'s own command (it stops inetd and saves the choice) */\n'
     '\t\tqcsapi_wifi_run_script("router_command.sh", "enable_telnet_srv 0");\n'
     '\t}\n',
     "5 GHz module's passwordless telnet switched off", marker="CVE-2025-3461, unpatched")

# --- not built: wsdd2, lld2d -------------------------------------------------------------------
edit("Makefile", "obj-y += wsdd2\n",
     "# lean: no wsdd2 (Windows network discovery for Samba, which is gone)\n", "wsdd2 not built")
edit("Makefile", "obj-y += lltd.arm\n",
     "# lean: no lld2d (closed LLTD responder, never started)\n", "lld2d not built")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add"] + [f"release/src/router/{f}" for f in sorted(set(TOUCHED))], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: ASUS code review (CSRF, pre-login hang, files without "
                    "login, format strings, TFTP replacing router files, 5 GHz module telnet off, "
                    "wsdd2/lld2d not built)"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
