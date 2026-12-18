#!/usr/bin/env python3
"""Security fixes from the inventory of the lean image (each code path verified first).

1. httpd: unescape() from Merlin 386 (CVE-2022-26376). The 384 version decoded "%" followed by
   anything and moved the rest of the string with an overlapping strlcpy(); it runs on every
   request, including the login page, before authentication.
2. udhcpc (WAN DHCP client): the IP total length comes from the sender and replaced the checked
   read length; a short value made the length negative and memcpy() ran off the buffer. Packets
   too short to hold IP + UDP + a DHCP header are now ignored.
3. l2tpd: peer host name terminated one byte past the buffer ([len+1] -> [len]); only runs with
   an L2TP WAN, fixed anyway.
4. LLTD: the closed lld2d responder (Windows network-map icons only; reported with an
   out-of-bounds write that cannot be patched in a binary) is no longer started.
5. Quantenna TFTP server (serves /tmp to the 5 GHz module, including its settings with the
   main network's passphrase):
   a. guest Wi-Fi networks (2.4 GHz wl0.x, 5 GHz vlan4000-4002) can no longer reach it: added to
      the existing per-guest ebtables isolation, which rc flushes and rebuilds as a whole;
   b. nobody can overwrite the module's boot files or settings (the module only reads them),
      and every read of the settings is logged with the reader's address.
   The module's own traffic is untouched (untagged main link, same file names).

Usage: 30-security-fixes.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")


def edit(path, old, new, what, marker=None):
    """marker: text only an applied edit leaves; needed where a later edit changes this one's text"""
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    n = text.count(old)
    if (marker and marker in text) or (new and new in text and n <= new.count(old)):
        print(f"  {what}: already applied"); return
    if n != 1:
        sys.exit(f"ERROR {what}: expected 1 match in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


# 1. httpd unescape (from 386.14_2 cgi.c)
edit("httpd/cgi.c",
     "\t\tif (*s == '%') {\n"
     "\t\t\tsscanf(s + 1, \"%02x\", &c);\n"
     "\t\t\t*s++ = (char) c;\n"
     "\t\t\tstrlcpy(s, s + 2, strlen(s) + 1);\n"
     "\t\t}\n",
     "\t\tif (*s == '%') {\n"
     "\t\t\t/* lean: from 386 (CVE-2022-26376): only real %xx, no overlapping strlcpy */\n"
     "\t\t\tif (isxdigit((unsigned char) s[1]) && isxdigit((unsigned char) s[2])) {\n"
     "\t\t\t\tsscanf(s + 1, \"%02x\", &c);\n"
     "\t\t\t\t*s++ = (char) c;\n"
     "\t\t\t\tmemmove(s, s + 2, strlen(s + 2) + 1);\t/* including the '\\0' */\n"
     "\t\t\t} else\n"
     "\t\t\t\ts++;\n"
     "\t\t}\n",
     "httpd unescape")
edit("httpd/cgi.c", "#include <string.h>\n#include <unistd.h>\n",
     "#include <string.h>\n#include <ctype.h>\t/* lean: isxdigit() */\n#include <unistd.h>\n",
     "httpd ctype.h")

# 2. udhcpc
edit("busybox/networking/udhcp/dhcpc.c",
     "\t/* ignore any extra garbage bytes */\n\tbytes = ntohs(packet.ip.tot_len);\n",
     "\t/* ignore any extra garbage bytes */\n\tbytes = ntohs(packet.ip.tot_len);\n"
     "\t/* lean: tot_len is the sender's word; a short one made bytes negative for memcpy() below */\n"
     "\tif (bytes < (int) (sizeof(packet.ip) + sizeof(packet.udp) + offsetof(struct dhcp_packet, options))) {\n"
     "\t\tlog1(\"packet is too short, ignoring\");\n"
     "\t\treturn -2;\n"
     "\t}\n",
     "udhcpc length check")

# 3. l2tpd
edit("rp-l2tp/tunnel.c", "    tunnel->peer_hostname[len+1] = 0;\n",
     "    tunnel->peer_hostname[len] = 0;\t/* lean: was [len+1], one past the end */\n",
     "l2tpd host name")

# 4. no lld2d
edit("rc/services.c", "int start_lltd(void)\n{\n\tchdir(\"/usr/sbin\");\n",
     "int start_lltd(void)\n{\n"
     "\t/* lean: the closed LLTD responder only draws Windows' network map and cannot be patched */\n"
     "\treturn 0;\n\n"
     "\tchdir(\"/usr/sbin\");\n",
     "no LLTD responder")

# 5a. guests cannot reach tftpd (RT-AC87U branch of lanaccess_mssid_ban)
anchor = ('\teval("ebtables", "-t", "broute", "-A", "BROUTING", "-i", (char*)limited_ifname_real, '
          '"-p", "ipv4", "--ip-dst", lan_subnet, "--ip-proto", "tcp", "-j", "DROP");\n')
edit("rc/lan.c", anchor, anchor +
     "\t/* lean: guests must not reach the TFTP server the Quantenna module boots from (it serves\n"
     "\t * /tmp, including the 5 GHz settings with the main network's passphrase) */\n"
     '\teval("ebtables", "-A", "INPUT", "-i", (char*)limited_ifname_real, "-p", "ipv4", '
     '"--ip-proto", "udp", "--ip-dport", "69", "-j", "DROP");\n',
     "guest TFTP block")

# 5b. tftpd: protect the module's files, log reads of its settings
edit("tftp/tftpd.c", '#include "tftp.h"\n',
     '#include "tftp.h"\n#include <syslog.h>\n#include <unistd.h>\n\n'
     "/* lean: the Quantenna module only reads its boot files (copied from /rom/qtn) and settings */\n"
     "static int\nlean_protected (const char *name)\n{\n  char p[128];\n\n"
     '  if (!strcmp (name, "stateless_slave_config"))\n    return 1;\n'
     '  snprintf (p, sizeof (p), "/rom/qtn/%s", name);\n'
     "  return access (p, F_OK) == 0;\n}\n",
     "tftpd helper", marker="lean_protected (const char *name)")
edit("tftp/tftpd.c",
     "      switch (opcode)\t\t/* case one and two are valid on port 69 or server port... no other codes are */\n",
     "      /* lean: nobody may overwrite the module's boot files or settings; log who reads the\n"
     "       * settings (they hold the 5 GHz passphrase) */\n"
     "      if (opcode == 2 && lean_protected (filename))\n\t{\n"
     '\t  syslog (LOG_WARNING, "tftpd: refused write of %s from %s", filename,\n'
     "\t\t  inet_ntoa (client.sin_addr));\n\t  continue;\n\t}\n"
     '      if (opcode == 1 && !strcmp (filename, "stateless_slave_config"))\n'
     '\tsyslog (LOG_INFO, "tftpd: %s read by %s", filename, inet_ntoa (client.sin_addr));\n'
     "      switch (opcode)\t\t/* case one and two are valid on port 69 or server port... no other codes are */\n",
     "tftpd write protection", marker="lean_protected (filename)")

# 5c. uploads only from the module's own subnets (CVE-2023-47678: any LAN host could write top-level
# /tmp files; rc copies the module's bootcfg.tgz upload into /asus_jffs as its configuration backup).
# The module reaches 1.1.1.1 from 1.1.1.0/24 (boot) or 169.254.39.0/24 (RPC). Refusals get a TFTP
# error at once, so a client never waits on a timeout.
edit("tftp/tftpd.c", "static int\nlean_protected (const char *name)\n",
     "/* lean: the Quantenna module's subnets, 1.1.1.0/24 and 169.254.39.0/24 */\n"
     "static int\nlean_from_module (struct in_addr a)\n{\n"
     "  unsigned long h = ntohl (a.s_addr) & 0xffffff00UL;\n\n"
     "  return h == 0x01010100UL || h == 0xa9fe2700UL;\n}\n\n"
     "/* lean: TFTP error 2 (access violation) from port 69, so the client gives up at once */\n"
     "static void\nlean_refuse (int sock, struct sockaddr_in *c, const char *why)\n{\n"
     "  char pkt[128];\n  int len = snprintf (pkt + 4, sizeof (pkt) - 4, \"%s\", why) + 5;\n\n"
     "  pkt[0] = 0; pkt[1] = 5; pkt[2] = 0; pkt[3] = 2;\n"
     "  sendto (sock, pkt, len, 0, (struct sockaddr *) c, sizeof (*c));\n}\n\n"
     "static int\nlean_protected (const char *name)\n",
     "tftpd refuse helpers", marker="lean_from_module (struct in_addr a)")
edit("tftp/tftpd.c",
     "      if (opcode == 2 && lean_protected (filename))\n\t{\n"
     '\t  syslog (LOG_WARNING, "tftpd: refused write of %s from %s", filename,\n'
     "\t\t  inet_ntoa (client.sin_addr));\n\t  continue;\n\t}\n",
     "      if (opcode == 2 && (lean_protected (filename) || !lean_from_module (client.sin_addr)))\n\t{\n"
     '\t  lean_refuse (sock, &client, "Access violation");\n'
     '\t  syslog (LOG_WARNING, "tftpd: refused write of %s from %s", filename,\n'
     "\t\t  inet_ntoa (client.sin_addr));\n\t  continue;\n\t}\n",
     "tftpd writes only from the module", marker="!lean_from_module (client.sin_addr)")

subprocess.run(["git", "-C", LEAN, "add", "-f"] + [f"release/src/router/{f}" for f in (
    "httpd/cgi.c", "busybox/networking/udhcp/dhcpc.c", "rp-l2tp/tunnel.c", "rc/services.c",
    "rc/lan.c", "tftp/tftpd.c")], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: security fixes (httpd unescape CVE-2022-26376, "
                    "udhcpc length, l2tpd, no lld2d, guest/tftpd isolation)"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                     text=True).stdout.strip())
