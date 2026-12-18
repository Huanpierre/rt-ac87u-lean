#!/usr/bin/env python3
"""Fixes from the second, from-scratch review (five independent reviewers), and tuning for many
concurrent connections. Port Isolation's own fixes (LAN 1, ISP VLAN tag) are in portiso/ and
installed by 34-port-isolation.py.

Quantenna TFTP server (tftpd, LAN only; the 5 GHz module boots from it):
  * One malformed datagram (or a receive error) made it exit. rc starts it only at boot, so a
    later 5 GHz module reset could no longer load the module: it now carries on.
  * Packets that arrived while a transfer was running could be dropped (errno left at EAGAIN).
  * Any LAN device could read any file directly in /tmp, including "settings", the full
    configuration (router password, Wi-Fi keys) that Administration > Save setting leaves there,
    and the system log. Now: the module's boot files from anywhere (its boot loader), anything
    else only from the module's subnets, and the saved configuration and logs never.
  * Writes (module subnets only, as before) also refuse dot names and anything in /tmp that is
    a link, directory or device (fopen would follow a link out of /tmp).

Tuning (many long-lived connections, WAN throughput; hardware NAT stays on):
  * TCP connection timeouts: an idle established connection is kept 2 h 4 min instead of 40 min
    (RFC 5382; chat sessions left idle were cut), closing states cleared about twice as fast. A
    router on the stock values (or none, or all-zero) is moved over; values set by hand stay.
    Timeouts are also written where newer kernels keep them (the emulator), so they can be tested.
  * nf_conntrack_checksum=0: no checksum recomputed for every slow-path packet (OpenWrt default).
  * dnsmasq dns-forward-max 1000 when not set (its own 150 runs out with many clients after a
    WAN blip). Diversion's dnsmasq.conf.add is appended last, so its values still win.

Hardening:
  * No ICMP redirects or source routing, sent or obeyed, on every interface.
  * The LAN-facing daemons built with stack protection and full RELRO/BIND_NOW: httpd, dnsmasq,
    miniupnpd, tftpd (dropbear already was). uClibc provides the guard (ld-uClibc.so.0).
  * Pages of removed features still reachable by URL removed (AiDisk, printer, media server,
    OpenVPN pages; a 217 KB captive-portal template).

Housekeeping: the stand-in libraries' built .so files are no longer committed (a fresh checkout
could ship a stale one); the comment about stale settings says what really happens.

Version 384.13_10-lean4.

Usage: 39-second-review.py /build/merlin-lean      (idempotent)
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


# --- Quantenna TFTP server -----------------------------------------------------------------------
TF = "tftp/tftpd.c"
edit(TF, '#include <syslog.h>\n#include <unistd.h>\n',
     '#include <syslog.h>\n#include <unistd.h>\n#include <sys/stat.h>\n', "tftpd: sys/stat.h")

edit(TF,
     '  snprintf (p, sizeof (p), "/rom/qtn/%s", name);\n  return access (p, F_OK) == 0;\n}\n',
     '  snprintf (p, sizeof (p), "/rom/qtn/%s", name);\n  return access (p, F_OK) == 0;\n}\n'
     '\n'
     '/* lean: what the module reads at boot: copies of /rom/qtn (and its boot/ directory) and its\n'
     ' * settings. Its boot loader may not use the module subnets, so these are served to anyone. */\n'
     'static int\n'
     'lean_boot_file (const char *name)\n'
     '{\n'
     '  char p[160];\n'
     '\n'
     '  if (!strcmp (name, "stateless_slave_config"))\n'
     '    return 1;\n'
     '  snprintf (p, sizeof (p), "/rom/qtn/%s", name);\n'
     '  if (access (p, F_OK) == 0)\n'
     '    return 1;\n'
     '  snprintf (p, sizeof (p), "/rom/qtn/boot/%s", name);\n'
     '  return access (p, F_OK) == 0;\n'
     '}\n'
     '\n'
     '/* lean: never served or replaced: the configuration Administration > Save setting leaves in\n'
     ' * /tmp (router password, Wi-Fi keys), the uploaded one, and the system log */\n'
     'static int\n'
     'lean_private (const char *name)\n'
     '{\n'
     '  return !strncmp (name, "settings", 8) || !strncmp (name, "syslog.log", 10);\n'
     '}\n'
     '\n'
     '/* lean: a plain file name in /tmp: no path, no dot names, and nothing there that is a link,\n'
     ' * directory or device (fopen would follow a link out of /tmp) */\n'
     'static int\n'
     'lean_plain_name (const char *name)\n'
     '{\n'
     '  char p[256];\n'
     '  struct stat st;\n'
     '\n'
     "  if (!name[0] || name[0] == '.' || strchr (name, '/') || strchr (name, '\\\\'))\n"
     '    return 0;\n'
     '  snprintf (p, sizeof (p), "/tmp/%s", name);\n'
     '  if (lstat (p, &st) == 0 && !S_ISREG (st.st_mode))\n'
     '    return 0;\n'
     '  return 1;\n'
     '}\n',
     "tftpd: boot-file, private-file and plain-name checks", marker="lean_plain_name (const char *name)")

edit(TF,
     '\t  waitpid (-1, &status, WNOHANG);\n\t  n =\n\t    recvfrom (',
     '\t  waitpid (-1, &status, WNOHANG);\n'
     '\t  errno = 0;\t/* lean: a packet received while a child runs was dropped (errno stayed EAGAIN) */\n'
     '\t  n =\n\t    recvfrom (',
     "tftpd: packets not dropped while a transfer runs", marker="errno = 0;\t/* lean")
edit(TF,
     '\t  if (n < 0 && errno != EAGAIN)\n\t    {\n'
     '\t      printf ("The server could not receive from the client");\n\t      return 0;\n\t    }\n',
     '\t  if (n < 0 && errno != EAGAIN)\n\t    {\n'
     '\t      /* lean: not fatal: rc starts tftpd once, and the 5 GHz module needs it after a reset */\n'
     '\t      n = 0;\n\t      usleep (100000);\n\t      continue;\n\t    }\n',
     "tftpd: a receive error doesn't stop it")
edit(TF,
     '\t    printf ("Malformed tftp packet.\\n");\n\n\t  return 0;\n\t}\n',
     '\t    printf ("Malformed tftp packet.\\n");\n\n'
     '\t  continue;\t/* lean: one bad datagram from the LAN used to stop the server */\n\t}\n',
     "tftpd: a malformed packet doesn't stop it")
edit(TF,
     '      if (opcode == 2 && (lean_protected (filename) || !lean_from_module (client.sin_addr)))\n'
     '\t{\n'
     '\t  lean_refuse (sock, &client, "Access violation");\n'
     '\t  syslog (LOG_WARNING, "tftpd: refused write of %s from %s", filename,\n'
     '\t\t  inet_ntoa (client.sin_addr));\n'
     '\t  continue;\n'
     '\t}\n',
     '      if (opcode == 2 && (lean_protected (filename) || !lean_from_module (client.sin_addr)\n'
     '\t\t\t  || lean_private (filename) || !lean_plain_name (filename)))\n'
     '\t{\n'
     '\t  lean_refuse (sock, &client, "Access violation");\n'
     '\t  syslog (LOG_WARNING, "tftpd: refused write of %s from %s", filename,\n'
     '\t\t  inet_ntoa (client.sin_addr));\n'
     '\t  continue;\n'
     '\t}\n'
     '      /* lean: reads: the module\'s boot files from anywhere, anything else only from the\n'
     '       * module\'s subnets, and never the saved configuration or the logs */\n'
     '      if (opcode == 1 && (lean_private (filename) || !lean_plain_name (filename)\n'
     '\t\t\t  || (!lean_boot_file (filename) && !lean_from_module (client.sin_addr))))\n'
     '\t{\n'
     '\t  lean_refuse (sock, &client, "Access violation");\n'
     '\t  syslog (LOG_WARNING, "tftpd: refused read of %s from %s", filename,\n'
     '\t\t  inet_ntoa (client.sin_addr));\n'
     '\t  continue;\n'
     '\t}\n',
     "tftpd: reads limited, writes checked for plain names", marker="tftpd: refused read of")

# --- tuning ----------------------------------------------------------------------------------------
CT_TCP = "0 7440 60 30 60 60 10 60 30 0"   # -, established, syn_sent, syn_recv, fin_wait, time_wait,
                                           # close, close_wait, last_ack, -
edit("shared/defaults.c",
     '\t{ "ct_tcp_timeout", "", CKN_STR100,',
     f'\t{{ "ct_tcp_timeout", "{CT_TCP}", CKN_STR100,', "TCP timeouts default")

old_path = ('\tsprintf((char *) buf, "/proc/sys/net/ipv4/netfilter/ip_conntrack_%s_timeout%s%s",\n'
            '\t\ttype, (name && name[0]) ? "_" : "", name ? name : "");\n')
edit("rc/common.c", old_path,
     old_path +
     '\tif (!f_exists((const char *) buf))\t/* lean: kernels without the old names (the emulator) */\n'
     '\t\tsprintf((char *) buf, "/proc/sys/net/netfilter/nf_conntrack_%s_timeout%s%s",\n'
     '\t\t\ttype, (name && name[0]) ? "_" : "", name ? name : "");\n',
     "conntrack timeouts also where newer kernels keep them", count=2,
     marker="/* lean: kernels without the old names")

edit("rc/common.c",
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_tcp_timeout"));\n'
     '\tif (strcmp(p, "0 0 0 0 0 0 0 0 0 0") && sscanf(',
     '\t/* lean: TCP timeouts for many long-lived connections (39-second-review.py): an idle\n'
     '\t   established connection is kept 2 h 4 min instead of 40 min (RFC 5382; chat sessions left\n'
     '\t   open were cut), closing ones are cleared about twice as fast. A router on the stock values,\n'
     '\t   none or all-zero is moved over; values set by hand stay. */\n'
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_tcp_timeout"));\n'
     '\tif (!p[0] || !strcmp(p, "0 2400 120 60 120 120 10 60 30 0") || !strcmp(p, "0 0 0 0 0 0 0 0 0 0"))\n'
     f'\t\tnvram_set("ct_tcp_timeout", "{CT_TCP}");\n'
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_tcp_timeout"));\n'
     '\tif (strcmp(p, "0 0 0 0 0 0 0 0 0 0") && sscanf(',
     "TCP timeouts: stock values moved over", marker="TCP timeouts for many long-lived connections")

# conntrack checksum off: added to 36-tuning.py (its be_liberal block), checked here
if "nf_conntrack_checksum" not in open(os.path.join(R, "rc/common.c"), encoding="latin-1").read():
    sys.exit("ERROR conntrack checksum: run 36-tuning.py first")
print("  conntrack checksum off (36-tuning.py): present")

edit("rc/services.c",
     '\t\tif (max_queries)\n\t\t\tfprintf(fp, "dns-forward-max=%d\\n", max(150, min(max_queries, 10000)));\n',
     '\t\tif (max_queries == 0)\n'
     "\t\t\tmax_queries = 1000;\t/* lean: dnsmasq's own 150 runs out with many clients after a WAN blip */\n"
     '\t\tif (max_queries)\n\t\t\tfprintf(fp, "dns-forward-max=%d\\n", max(150, min(max_queries, 10000)));\n',
     "dnsmasq dns-forward-max 1000")

# --- hardening -------------------------------------------------------------------------------------
edit("rc/firewall.c",
     '\t\t\t\t\tstrncmp(file->d_name, "all", NAME_MAX) == 0 ? "-1" : "1", 0, 0);\n',
     '\t\t\t\t\tstrncmp(file->d_name, "all", NAME_MAX) == 0 ? "-1" : "1", 0, 0);\n'
     '\t\t\t\t/* lean: no ICMP redirects or source-routed packets, sent or obeyed */\n'
     '\t\t\t\tsnprintf(name, sizeof(name), "/proc/sys/net/ipv4/conf/%s/accept_redirects", file->d_name);\n'
     '\t\t\t\tf_write_string(name, "0", 0, 0);\n'
     '\t\t\t\tsnprintf(name, sizeof(name), "/proc/sys/net/ipv4/conf/%s/send_redirects", file->d_name);\n'
     '\t\t\t\tf_write_string(name, "0", 0, 0);\n'
     '\t\t\t\tsnprintf(name, sizeof(name), "/proc/sys/net/ipv4/conf/%s/accept_source_route", file->d_name);\n'
     '\t\t\t\tf_write_string(name, "0", 0, 0);\n',
     "no ICMP redirects or source routing")

SSP = "-fstack-protector --param ssp-buffer-size=4"
NOW = "-Wl,-z,relro -Wl,-z,now"
edit("httpd/Makefile", "CFLAGS += -Os -Wall $(EXTRACFLAGS)\n",
     f"CFLAGS += -Os -Wall $(EXTRACFLAGS)\nCFLAGS += {SSP}\t# lean: hardening (39-second-review.py)\n",
     "httpd: stack protector")
edit("httpd/Makefile", "\t@$(CC) -o $@ $(OBJS) $(LIBS) $(EXTRALDFLAGS)\n",
     f"\t@$(CC) -o $@ $(OBJS) $(LIBS) $(EXTRALDFLAGS) {NOW}\n", "httpd: full RELRO")
edit("tftp/Makefile", "CFLAGS = -Os -Wall $(EXTRACFLAGS)\n",
     f"CFLAGS = -Os -Wall $(EXTRACFLAGS) {SSP} {NOW}\t# lean: hardening (39-second-review.py)\n",
     "tftpd: stack protector, full RELRO")
edit("Makefile",
     '\tCFLAGS="-Os -ffunction-sections -DASUSWRT -fdata-sections $(EXTRACFLAGS) -std=gnu99 \\\n',
     f'\tCFLAGS="-Os {SSP} -ffunction-sections -DASUSWRT -fdata-sections $(EXTRACFLAGS) -std=gnu99 \\\n',
     "dnsmasq: stack protector")
edit("Makefile",
     '\tLDFLAGS="-ffunction-sections -fdata-sections -Wl,--gc-sections $(EXTRALDFLAGS) \\\n'
     '\t\t$(if $(filter $(BUILD_NAME),RT-AX82_XD6 XD6_V2 ET12),-L$(TOP)/shared -lshared',
     f'\tLDFLAGS="-ffunction-sections -fdata-sections -Wl,--gc-sections $(EXTRALDFLAGS) {NOW} \\\n'
     '\t\t$(if $(filter $(BUILD_NAME),RT-AX82_XD6 XD6_V2 ET12),-L$(TOP)/shared -lshared',
     "dnsmasq: full RELRO")
mu = ('\t$(MAKE) -C $@ -f Makefile $(PARALLEL_BUILD) TESTS=0 \\\n'
      '\t    IPTABLESPATH=$(TOP)/$(IPTABLES) \\\n'
      '\t    EXTRACFLAGS="-Os $(EXTRACFLAGS)')
edit("Makefile", mu, mu.replace('EXTRACFLAGS="-Os $(EXTRACFLAGS)', f'EXTRACFLAGS="-Os {SSP} $(EXTRACFLAGS)'),
     "miniupnpd: stack protector")
mul = '\t    LDFLAGS="$(EXTRALDFLAGS) -ffunction-sections -fdata-sections -Wl,--gc-sections -L$(IPTC_LIBDIR) -L$(TOP)/e2fsprogs/lib" \\\n'
edit("Makefile", mul, mul.replace('LDFLAGS="$(EXTRALDFLAGS) ', f'LDFLAGS="$(EXTRALDFLAGS) {NOW} '),
     "miniupnpd: full RELRO", count=2)   # also the IGDv2 variant's rule (not built here)

DEAD = ["Advanced_AiDisk_samba.asp", "Advanced_AiDisk_ftp.asp", "Advanced_AiDisk_NFS.asp",
        "Advanced_AiDisk_webdav.asp", "aidisk.asp", "switch_AiDisk_app.asp", "get_webdavInfo.asp",
        "PrinterServer.asp", "mediaserver.asp", "Advanced_VPN_OpenVPN.asp",
        "Advanced_OpenVPNClient_Content.asp", "ajax_openvpn_client_status.xml",
        "Captive_Portal_Advanced_template.js.new"]
edit("www/Makefile",
     "\trm -f $(INSTALLDIR)/www/api.asp\n",
     "\trm -f $(INSTALLDIR)/www/api.asp\n"
     "# lean: pages of removed features, hidden from the menu but still reachable by URL (39)\n"
     + "".join(f"\trm -f $(INSTALLDIR)/www/{f}\n" for f in DEAD)
     + "\trm -rf $(INSTALLDIR)/www/aidisk\n",
     "pages of removed features removed", marker="still reachable by URL (39)")

# --- housekeeping ----------------------------------------------------------------------------------
edit("rc/format.c",
     " * For this boot only, not committed: flash keeps the stock values. */\n",
     " * Set at every boot without a commit of their own; the next commit (any Apply) saves them. */\n",
     "stale-settings comment")

gi = os.path.join(R, "lean_compat/.gitignore")
if not os.path.exists(gi):
    open(gi, "w").write("# built by make; never committed (a stale copy would ship from a fresh checkout)\n*.so\n*.so.*\n")
    print("  lean_compat: built libraries ignored by git")
for f in ("libbwdpi.so", "libnt.so", "libsqlite3.so.0"):
    if subprocess.run(["git", "-C", LEAN, "ls-files", "--error-unmatch", f"release/src/router/lean_compat/{f}"],
                      capture_output=True).returncode == 0:
        subprocess.run(["git", "-C", LEAN, "rm", "-q", "--cached", f"release/src/router/lean_compat/{f}"], check=True)
        print(f"  lean_compat/{f}: no longer committed")

VER = "release/src-rt-6.x.4708/version.conf"
v = open(os.path.join(LEAN, VER)).read()
m = re.search(r"(?m)^EXTENDNO=10-lean(\d+)", v)
if not m or int(m.group(1)) < 4:
    open(os.path.join(LEAN, VER), "w").write(re.sub(r"(?m)^EXTENDNO=.*$", "EXTENDNO=10-lean4", v))
print("  version: 384.13_10-lean4")

files = ["tftp/tftpd.c", "tftp/Makefile", "shared/defaults.c", "rc/common.c", "rc/services.c",
         "rc/firewall.c", "rc/format.c", "httpd/Makefile", "Makefile", "www/Makefile",
         "lean_compat/.gitignore"]
subprocess.run(["git", "-C", LEAN, "add", "-f", VER] + [f"release/src/router/{f}" for f in files], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: second review (TFTP server, conntrack/DNS tuning, "
                    "hardening, dead pages); version 384.13_10-lean4"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
