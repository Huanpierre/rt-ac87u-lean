#!/usr/bin/env python3
"""Port security-updated package build rules from Merlin 386.14_2 into the 384.13 tree.

Usage: python3 20-backport.py <384-tree> <386-tree>

Each edit either replaces a whole rule span taken verbatim from the 386 Makefile, or makes a
targeted string substitution. Every edit must match exactly once, otherwise the script stops
without writing anything.
"""
import re
import sys

lean, ref = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
MK = f"{lean}/release/src/router/Makefile"
REF = f"{ref}/release/src/router/Makefile"
src = open(MK).read().split("\n")
refl = open(REF).read().split("\n")
log = []


def span(lines, start_re, end_re):
    """[start, end) from the line matching start_re to the end of the paragraph holding end_re."""
    s = [i for i, l in enumerate(lines) if re.match(start_re, l)]
    if len(s) != 1:
        sys.exit(f"start pattern {start_re!r} matched {len(s)} times")
    s = s[0]
    e = next((i for i in range(s, len(lines)) if re.match(end_re, lines[i])), None)
    if e is None:
        sys.exit(f"end pattern {end_re!r} not found after {start_re!r}")
    while e < len(lines) and lines[e].strip() != "":
        e += 1
    return s, e


def replace_span(name, start_re, end_re, new_lines):
    global src
    s, e = span(src, start_re, end_re)
    src = src[:s] + new_lines + src[e:]
    log.append(f"{name:<14} rules replaced ({e - s} -> {len(new_lines)} lines)")


def from_ref(start_re, end_re, subs=()):
    s, e = span(refl, start_re, end_re)
    text = "\n".join(refl[s:e])
    for a, b in subs:
        if a not in text:
            sys.exit(f"substitution {a!r} not found in 386 block {start_re!r}")
        text = text.replace(a, b)
    return text.split("\n")


def sub_once(name, old, new):
    global src
    text = "\n".join(src)
    n = text.count(old)
    if n != 1:
        sys.exit(f"{name}: expected 1 match, found {n}: {old!r}")
    src = text.replace(old, new).split("\n")
    log.append(f"{name:<14} {new.strip()[:70]}")


# --- dnsmasq 2.90: build against the unified OpenSSL (openssl -> 1.1.1w), -std=gnu99
replace_span("dnsmasq", r"^dnsmasq:", r"^dnsmasq:", from_ref(r"^dnsmasq:", r"^dnsmasq:"))

# --- dropbear 2022.83 (+ CVE-2023-48795 Terrapin fix): same configure, hardening probe off
#     (the 2012 toolchain/uClibc lacks the stack-protector runtime the probe enables)
replace_span("dropbear", r"^dropbear/config\.h:", r"^dropbear/config\.h:",
             from_ref(r"^dropbear/config\.h:", r"^dropbear/config\.h:"))

# --- miniupnpd 2.3.6: new configure script and Makefile name, needs -lrt
replace_span("miniupnpd", r"^miniupnpd/config\.h:", r"^miniupnpd-clean:",
             from_ref(r"^miniupnpd/config\.h:", r"^miniupnpd-clean:"))

# --- zlib 1.2.12+: Makefile now appends its own ARFLAGS
sub_once("zlib", '@$(MAKE) -C zlib CC=$(CC) AR="ar rc" RANLIB=$(RANLIB) LD=$(LD) all',
         '@$(MAKE) -C zlib CC=$(CC) AR="ar" RANLIB=$(RANLIB) LD=$(LD) all')

# --- nettle 3.8.1
sub_once("nettle", "--enable-mini-gmp --disable-documentation --disable-shared\n",
         "--enable-mini-gmp --disable-documentation --disable-shared \\\n\t\t--disable-fat --disable-openssl\n")

# --- wget 1.24.5: unified OpenSSL, CA bundle via /etc/wgetrc
replace_span("wget", r"^wget/Makefile:", r"^wget-install:",
             from_ref(r"^wget/Makefile:", r"^wget-install:"))

# --- avahi 0.8
replace_span("avahi", r"^avahi/Makefile:", r"^avahi-install:",
             from_ref(r"^avahi/Makefile:", r"^avahi-install:"))

# --- nano 5.7
sub_once("nano", "$(if $(RTCONFIG_BCMARM),ac_cv_lib_ncursesw_get_wch=yes --enable-utf8,ac_cv_lib_ncursesw_get_wch=no --enable-tiny)",
         "ac_cv_lib_ncursesw_get_wch=no")

# --- curl 8.x: take 386's rules (target "curl"), keep the old "curl-7.21.7" names as aliases,
#     and build curl unconditionally: amtm and Diversion use /usr/sbin/curl.
curl = from_ref(r"^curl/configure:", r"^curl-clean:")
curl += ["",
         "# lean: 384-era target names used by obj- lines and other rules",
         "curl-7.21.7: curl",
         "\t@true",
         "curl-7.21.7-install: curl-install",
         "\t@true",
         "curl-7.21.7-clean: curl-clean",
         "\t@true"]
replace_span("curl", r"^curl-7\.21\.7:", r"^curl-7\.21\.7-clean:", curl)
sub_once("curl obj", "obj-$(RTCONFIG_OPENSSL11) += openssl-1.1.x\n",
         "obj-$(RTCONFIG_OPENSSL11) += openssl-1.1.x\nobj-y += openssl\nobj-y += curl\n")

# --- OpenSSL: one library for everything, 1.1.1w (+ Merlin CVE backports), as in Merlin 386.
#     "openssl" (previously 1.0.2u, EOL 2019) becomes an alias of openssl-1.1.x.
# (the 384 recipe has a blank line before its last two lines, so end at its "@touch $@")
replace_span("openssl", r"^openssl/Makefile:", r"^\t@touch \$@", [
    "# lean: OpenSSL 1.0.2 removed; the openssl symlink points at openssl-1.1.x",
    "openssl/Makefile: openssl-1.1.x/Makefile",
    "\t@true",
])
replace_span("openssl", r"^openssl: openssl/Makefile", r"^openssl-stage:", [
    "openssl: openssl-1.1.x",
    "\t@$(SEP)",
    "\t$(MAKE) $@-stage",
    "",
    "openssl-clean: openssl-1.1.x-clean",
    "\t@true",
    "",
    "ifeq ($(HND_ROUTER),y)",
    "INSTALLSUBDIR=",
    "else",
    "INSTALLSUBDIR=/openssl",
    "endif",
    "",
    "openssl-install:",
    "\tinstall -D openssl-1.1.x/apps/openssl $(INSTALLDIR)$(INSTALLSUBDIR)/usr/sbin/openssl",
    "\t$(STRIP) $(INSTALLDIR)$(INSTALLSUBDIR)/usr/sbin/openssl",
    "\tchmod 0500 $(INSTALLDIR)$(INSTALLSUBDIR)/usr/sbin/openssl",
    "\tln -sf openssl $(INSTALLDIR)$(INSTALLSUBDIR)/usr/sbin/openssl11",
    "\tinstall -D -m 0500 httpd/gencert.sh $(INSTALLDIR)$(INSTALLSUBDIR)/usr/sbin/gencert.sh",
    "",
    "openssl-stage:",
    "\t$(MAKE) -C openssl-1.1.x install_sw DESTDIR=$(STAGEDIR)",
])
replace_span("openssl-1.1.x", r"^openssl-1\.1\.x/Makefile:", r"^openssl-1\.1\.x-stage:", [
    "openssl-1.1.x/Makefile:",
    "\tcd openssl-1.1.x && \\",
    "\t./Configure $(HOSTCONFIG) --prefix=/usr --openssldir=/etc/ssl --cross-compile-prefix=' ' \\",
    "\t-O2 -ffunction-sections -fdata-sections -Wl,--gc-sections \\",
    "\tshared $(OPENSSL_CIPHERS) no-err no-async --api=1.0.0 \\",
    "\tno-aria no-sm2 no-sm3 no-sm4 \\",
    "\t--with-rand-seed=devrandom \\",
    "\t$(if $(filter y,$(HND_ROUTER)),,-DOPENSSL_PREFER_CHACHA_OVER_GCM)",
    "\t@$(MAKE) -C openssl-1.1.x depend",
    "\t@$(MAKE) -C openssl-1.1.x clean",
    "\t@touch $@",
    "",
    "openssl-1.1.x: openssl-1.1.x/Makefile",
    "\t$(MAKE) -C openssl-1.1.x $(PARALLEL_BUILD) && $(MAKE) $@-stage",
    "",
    "openssl-1.1.x-clean:",
    "\t[ ! -f openssl-1.1.x/Makefile ] || $(MAKE) -C openssl-1.1.x clean",
    "\t@rm -f openssl-1.1.x/Makefile",
    "",
    "openssl-1.1.x-install:",
    "\t$(SEP)",
    "\tinstall -D openssl-1.1.x/libcrypto.so.1.1 $(INSTALLDIR)/openssl-1.1.x/usr/lib/libcrypto.so.1.1",
    "\tinstall -D openssl-1.1.x/libssl.so.1.1 $(INSTALLDIR)/openssl-1.1.x/usr/lib/libssl.so.1.1",
    "\t$(STRIP) $(INSTALLDIR)/openssl-1.1.x/usr/lib/libssl.so.1.1",
    "\t$(STRIP) $(INSTALLDIR)/openssl-1.1.x/usr/lib/libcrypto.so.1.1",
    "",
    "# lean: DESTDIR is the OpenSSL 1.1 variable (INSTALL_PREFIX was 1.0's, and is ignored by",
    "# 1.1, which then installed ARM files into the build host's own /usr)",
    "openssl-1.1.x-stage:",
    "\t$(MAKE) -C openssl-1.1.x install_sw DESTDIR=$(STAGEDIR)",
])

open(MK, "w").write("\n".join(src))
print("\n".join(log))
