#!/usr/bin/env python3
"""Fixes from the independent review of the lean branch (all verified before applying).

1. dropbear: build with its hardening again (PIE, RELRO, BIND_NOW, stack protector). The
   386/main rule passed --disable-harden; stock 384 dropbear had all of these with this gcc.
2. curl and wget: no ASUS per-call logging. Both appended the full command line of the caller
   and its parents to /jffs/curllst and /jffs/wglst on every run (a password or token on a
   curl/wget command line would end up on flash). Stock 384 did not do this.
3. curl: built with zlib again (stock was), so --compressed works.
4. DNSSEC: add the 2024 root key (KSK-2024, tag 38696) next to the 2010/2017 ones. The DS
   record is the one dnsmasq 2.93 ships in trust-anchors.conf.
5. avahi: enable-wide-area=no (unicast DNS-SD is unused on a home LAN, and its queries are
   spoofable).
6. miniupnpd 2.3: port-forward ranges written as a-b (2.3 rejects a:b and exits, as 386 fixed),
   and ext_allow_private_ipv4=yes so UPnP keeps working on a private WAN address (double NAT,
   4G backup) as stock's miniupnpd 2.1 did.
7. SSH: no DSS host key generation (dropbear 2026 has no DSS; it only produced log noise).
8. WPS: install ASUS's prebuilt wps_monitor (byte-identical to stock's /bin/wps_monitor); the
   public 384 tree has the binary but not the Makefile that installs it (taken from 386).
The libbwdpi stand-in fix lives in lean-compat/bwdpi_compat.c (copied by 26-lean-compat.sh).

Usage: 29-review-fixes.py /build/merlin-lean      (idempotent)
"""
import os, re, shutil, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
REF386 = "/build/merlin-386/release/src/router"


def edit(path, old, new, what):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    n = text.count(old)
    # applied already: the new text is there and the old text no more often than the new one
    # carries it (an insertion keeps the old text, so "old is gone" is not the test)
    if new and new in text and n <= new.count(old):
        print(f"  {what}: already applied"); return
    if n != 1:
        sys.exit(f"ERROR {what}: expected 1 match in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


def edit_re(path, pattern, repl, done_marker, what):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    if done_marker in text:
        print(f"  {what}: already applied"); return
    new, n = re.subn(pattern, repl, text)
    if n != 1:
        sys.exit(f"ERROR {what}: expected 1 match in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(new)
    print(f"  {what}: applied")


# 1. dropbear hardening
edit("Makefile", "$(CONFIGURE) --disable-harden --disable-zlib --disable-pam",
     "$(CONFIGURE) --disable-zlib --disable-pam", "dropbear hardening")

# 2. no call logging
p = os.path.join(R, "curl/src/tool_main.c")
t = open(p, encoding="latin-1").read()
if "#if 1//def ASUSWRT" in t:
    t = t.replace("#if 1//def ASUSWRT", "#if 0 /* lean: no ASUS call logging to /jffs/curllst */")
    open(p, "w", encoding="latin-1").write(t); print("  curl call logging: applied")
else:
    print("  curl call logging: already applied")
edit("Makefile", '-DHAVE_PIPEFW) -std=gnu99 -DASUSWRT"', '-DHAVE_PIPEFW) -std=gnu99"',
     "wget call logging")

# wget: no iconv (IRI is off anyway). A reconfigure in a built tree finds the staged
# libiconv.so.2, which the image does not ship, and wget would not start.
edit("Makefile", "--disable-iri --without-included-regex ",
     "--disable-iri --without-included-regex am_cv_func_iconv=no ", "wget without iconv")

# 3. curl with zlib
edit("Makefile", "$(if $(RTCONFIG_TR069),--with-libssh2=$(STAGEDIR)/usr,--without-zlib) \\",
     "$(if $(RTCONFIG_TR069),--with-libssh2=$(STAGEDIR)/usr,) --with-zlib=$(STAGEDIR)/usr \\",
     "curl zlib")
edit("Makefile", "\ncurl: $(if $(RTCONFIG_OPENSSL11)$(RTCONFIG_OPENSSL10),openssl,)",
     "\ncurl: zlib $(if $(RTCONFIG_OPENSSL11)$(RTCONFIG_OPENSSL10),openssl,)", "curl after zlib")

# 4. DNSSEC KSK-2024
k17 = '"trust-anchor=.,20326,8,2,E06D44B80B8F1D39A95C0B0D7C65D08458E880409BBC683457104237C7F8EC8D\\n"\n'
k24 = '"trust-anchor=.,38696,8,2,683D2D0ACB8C9B712A1948B27F741219298D0A450D612C483AF444A4C0FB2B16\\n"\n'
edit("rc/services.c", k17, k17 + "\t\t            " + k24, "DNSSEC KSK-2024")

# 5. avahi wide-area off
edit("rc/services.c", 'fprintf(fp, "enable-wide-area=yes\\n");',
     'fprintf(fp, "enable-wide-area=no\\n");\t/* lean: unused, and its queries are spoofable */',
     "avahi wide-area")

# 6. miniupnpd 2.3
edit_re("rc/services.c",
        r'(portp = portv = strdup\(port\);\n(\s*)while \(portv && \(c = strsep\(&portp, ","\)\) != NULL\) \{\n)',
        r"\1\2\t{ char *r; for (r = c; *r; r++) if (*r == ':') *r = '-'; }\t/* lean: miniupnpd 2.3 wants a-b */\n",
        "miniupnpd 2.3 wants a-b", "upnp port ranges")
edit("rc/services.c", '"system_uptime=yes\\n"\n',
     '"system_uptime=yes\\n"\n\t\t\t\t\t"ext_allow_private_ipv4=yes\\n"\t/* lean: as stock miniupnpd 2.1 */\n',
     "upnp on a private WAN address")

# 7. no DSS host key
edit_re("rc/ssh.c", r'\n[ \t]*check_host_key\("dss", "sshd_dsskey", "/etc/dropbear/dropbear_dss_host_key"\) \|\n',
        "\n", 'check_host_key("rsa", "sshd_hostkey", "/etc/dropbear/dropbear_rsa_host_key") |\n\t    check_host_key("ecdsa"',
        "no DSS host key")

# 8. wps_monitor install rule
mk = os.path.join(R, "wps_arm/Makefile")
if not os.path.exists(mk):
    shutil.copy(os.path.join(REF386, "wps_arm/Makefile"), mk); print("  wps_arm Makefile: applied")
else:
    print("  wps_arm Makefile: already applied")

subprocess.run(["git", "-C", LEAN, "add", "-f", "release/src/router/Makefile",
                "release/src/router/curl/src/tool_main.c", "release/src/router/rc/services.c",
                "release/src/router/rc/ssh.c", "release/src/router/wps_arm/Makefile"], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: review fixes (dropbear hardening, no curl/wget "
                    "call logs, curl zlib, KSK-2024, avahi, miniupnpd 2.3 rc, no DSS, wps_monitor)"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                     text=True).stdout.strip())
