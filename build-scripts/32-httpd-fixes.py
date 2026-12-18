#!/usr/bin/env python3
"""Fixes from the audit of the 384 web server against published ASUS httpd vulnerabilities
(each code path checked in the lean tree; the closed web_hook.o is left alone).

1. CVE-2023-35086 (format string): logmessage() passed its formatted text to syslog() as the
   format, so user data with %n/%s in it (detwan.cgi's action_mode) reached a format string.
   Fixed once in shared/misc.c for every program that logs through it.
2. CVE-2023-39780 (command injection, on CISA's known-exploited list; used to backdoor ASUS
   routers): the bandwidth limiter's per-client rates from qos_bw_rulelist go unquoted into a
   /bin/sh script. rc now skips rules whose rates are not plain numbers (the web page only ever
   writes numbers; a restored settings file would bypass any check in httpd).
3. Pre-login DoS: a Content-Length above 2^31 became negative and the drain loops
   "while (cl--) fgetc()" ran ~4 billion times in the single-threaded server. Rejected as in
   Merlin 386, with chunked bodies (never supported) too.
4. Hardening, as in 386: base64 decode of the Authorization header leaves room for its NUL;
   post_buf_backup copies bounded; two websWrite() calls given "%s" instead of data as format;
   e-mail fields reject shell metacharacters, not only the backtick (CVE-2018-20334 class).

Usage: 32-httpd-fixes.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")


def edit(path, old, new, what, count=1):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    n = text.count(old)
    if new and text.count(new) >= count and n <= count * new.count(old):
        print(f"  {what}: already applied"); return
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


# 1. format string in logmessage
edit("shared/misc.c", "  syslog(level, buf);\n",
     "  syslog(level, \"%s\", buf);\t/* lean: CVE-2023-35086, never data as the format */\n",
     "logmessage format string")

# 2. bandwidth limiter rates (both loops over qos_bw_rulelist)
edit("rc/qos.c",
     '\t\tif ((vstrsep(p, ">", &enable, &addr, &dlc, &upc, &prio)) != 5) continue;\n',
     '\t\tif ((vstrsep(p, ">", &enable, &addr, &dlc, &upc, &prio)) != 5) continue;\n'
     '\t\t/* lean: CVE-2023-39780, the rates go unquoted into a /bin/sh script */\n'
     '\t\tif (!*dlc || !*upc || dlc[strspn(dlc, "0123456789.")] || upc[strspn(upc, "0123456789.")]) continue;\n',
     "bandwidth limiter rates", count=2)

# 3. negative Content-Length, chunked bodies
edit("httpd/httpd.c",
     "\t\t\tcl = strtoul( cp, NULL, 0 );\n\t\t}\n",
     "\t\t\tcl = strtoul( cp, NULL, 0 );\n"
     "\t\t\tif (cl < 0) {\t/* lean: from 386, else while (cl--) runs ~2^32 times */\n"
     "\t\t\t\tsend_error( 400, \"Bad Request\", (char*) 0, \"Illegal HTTP Format.\" );\n"
     "\t\t\t\treturn;\n\t\t\t}\n\t\t}\n"
     "\t\telse if (strncasecmp( cur, \"Transfer-Encoding:\", 18 ) == 0) {\n"
     "\t\t\tcp = &cur[18];\n\t\t\tcp += strspn( cp, \" \\t\" );\n"
     "\t\t\tif (strstr( cp, \"chunked\" )) {\n"
     "\t\t\t\tsend_error( 400, \"Bad Request\", (char*) 0, \"Illegal HTTP Format.\" );\n"
     "\t\t\t\treturn;\n\t\t\t}\n\t\t}\n",
     "Content-Length / chunked")

# 4. hardening
edit("httpd/web.c",
     "l = b64_decode( &(authorization_t[0]), (unsigned char*) authinfo, sizeof(authinfo) );\n",
     "l = b64_decode( &(authorization_t[0]), (unsigned char*) authinfo, sizeof(authinfo) - 1 );\t/* lean: room for the NUL */\n",
     "Authorization decode bound")
edit("httpd/web.c", '\t\tsprintf(post_buf_backup, "?%s", post_buf);\n',
     '\t\tsnprintf(post_buf_backup, sizeof(post_buf_backup), "?%s", post_buf);\t/* lean: bounded */\n',
     "post_buf_backup copy")
edit("httpd/web.c", '\t\tsprintf(post_buf_backup, "?%s", query);\n',
     '\t\tsnprintf(post_buf_backup, sizeof(post_buf_backup), "?%s", query);\t/* lean: bounded */\n',
     "post_buf_backup query copy")
edit("httpd/web.c", '\t\twebsWrite(wp, "\\t%s: \\"", k);\n\t\twebsWrite(wp, v);\n',
     '\t\twebsWrite(wp, "\\t%s: \\"", k);\n\t\twebsWrite(wp, "%s", v);\t/* lean: data is not a format */\n',
     "nvram value websWrite")
edit("httpd/aspbw.c", "\t\t\tret += websWrite(wp, buf);\n",
     "\t\t\tret += websWrite(wp, \"%s\", buf);\t/* lean: data is not a format */\n", "aspbw websWrite")
edit("httpd/web.c", "\t\t\t\t\tif (strchr(value, '`') != NULL)\n",
     "\t\t\t\t\tif (strpbrk(value, \"`$;|&'\\\"\\\\<>()\\r\\n\") != NULL)\t/* lean: not just ` */\n",
     "e-mail fields")

subprocess.run(["git", "-C", LEAN, "add"] + [f"release/src/router/{f}" for f in (
    "shared/misc.c", "rc/qos.c", "httpd/httpd.c", "httpd/web.c", "httpd/aspbw.c")], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: httpd fixes (CVE-2023-35086, CVE-2023-39780, "
                    "negative Content-Length DoS, hardening)"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                     text=True).stdout.strip())
