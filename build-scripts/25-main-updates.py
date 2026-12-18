#!/usr/bin/env python3
"""Second backport pass: build rules for packages taken from Merlin's current main branch
(3004.388 line, Dec 2026) instead of 386.14_2.

Usage: python3 25-main-updates.py <lean-tree> <main-tree>

Same rules as 20-backport.py: every edit must match exactly once or nothing is written.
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
        if text.count(a) != 1:
            sys.exit(f"substitution {a!r} found {text.count(a)} times in main block {start_re!r}")
        text = text.replace(a, b)
    return text.split("\n")


def sub_once(name, old, new):
    global src
    text = "\n".join(src)
    n = text.count(old)
    if n == 0 and text.count(new) == 1:
        return  # already applied
    if n != 1:
        sys.exit(f"{name}: expected 1 match, found {n}: {old!r}")
    src = text.replace(old, new).split("\n")
    log.append(f"{name:<14} {new.strip()[:70]}")


# --- dnsmasq 2.93 (main's rule; its XD6/ET12-only parts are inert for this model)
replace_span("dnsmasq", r"^dnsmasq:", r"^dnsmasq:", from_ref(r"^dnsmasq:", r"^dnsmasq:"))

# --- dropbear 2026.94: keep the 386 rule (main's adds -lnvram -lshared for two newer ASUS
#     hooks, patched out below); force C99 for the 2011 compiler, whose default is gnu89
sub_once("dropbear", 'CPPFLAGS="-O2 -Wall $(EXTRACFLAGS) -DARGTYPE=3',
         'CPPFLAGS="-O2 -Wall -std=gnu99 $(EXTRACFLAGS) -DARGTYPE=3')


def patch_file(path, old, new, name="dropbear"):
    """Replace old with new exactly once; a file already patched is left alone."""
    text = open(path).read()
    if new in text and text.count(old) <= new.count(old):
        return  # already applied (old may be part of new, or new part of old)
    if text.count(old) != 1:
        sys.exit(f"{path}: expected 1 match, found {text.count(old)}: {old[:60]!r}")
    open(path, "w").write(text.replace(old, new))
    log.append(f"{name:<14} {path.rsplit('/', 1)[-1]}: {new.strip().splitlines()[0][:60]}")


DB = f"{lean}/release/src/router/dropbear/src"
# IS_PTCSRV_LOCKED is the 386+ lock-state query; 384's closed libptcsrv/protect_srv only take
# events. Without it Dropbear behaves as 384's did: every failure is still reported (protect_srv
# acts on those), the extra "already locked" refusal is skipped.
patch_file(f"{DB}/svr-auth.c",
           "#ifdef SECURITY_NOTIFY\n\tif (IS_PTCSRV_LOCKED(",
           "#if defined(SECURITY_NOTIFY) && defined(HAVE_PTCSRV_LOCK_QUERY) /* not in 384's libptcsrv */\n"
           "\tif (IS_PTCSRV_LOCKED(")
# asus_openssl_crypt (main's libshared) verifies SHA-512 "$6$" hashes that uClibc's crypt()
# can't; 384 stores MD5-crypt hashes, which crypt() handles. Without it an unreadable hash
# takes Dropbear's own "account locked" path (testcrypt == NULL) and is refused.
patch_file(f"{DB}/svr-authpasswd.c",
           "\t\ttestcrypt = crypt(password, passwdcrypt);\n"
           "\t\tif(testcrypt == NULL || *testcrypt == '\\0'){\n",
           "\t\ttestcrypt = crypt(password, passwdcrypt);\n"
           "#ifdef HAVE_ASUS_OPENSSL_CRYPT /* main's libshared only; not in 384 */\n"
           "\t\tif(testcrypt == NULL || *testcrypt == '\\0'){\n")
patch_file(f"{DB}/svr-authpasswd.c",
           "\t\t\ttestcrypt = crypt_buf;\n\t\t}\n",
           "\t\t\ttestcrypt = crypt_buf;\n\t\t}\n#endif\n")

# --- miniupnpd 2.3.11 (main's rule; RT-AC87U has UPNPIGD2=n, so the igdv2 branch is unused)
replace_span("miniupnpd", r"^miniupnpd/config\.h:", r"^miniupnpd-clean:",
             from_ref(r"^miniupnpd/config\.h:", r"^miniupnpd-clean:"))

# main's getifaddr.c has its BCMARM ifaddrs.c include twice (a merge slip; main's HND builds
# never compile that branch). Keep one, as 386's 2.3.6 has.
INC = '#if defined(BCMARM)\n#include "ifaddrs.c"\n#endif\n'
patch_file(f"{lean}/release/src/router/miniupnpd/getifaddr.c", INC + INC, INC, "miniupnpd")

# --- curl 8.17.0: main's configure options; this tree has no $(OPENSSL) variable, and
#     OpenSSL is always built here, so point at the staged 1.1.1w directly
curl = from_ref(r"^curl/configure:", r"^curl-clean:", subs=[
    ("$(if $(OPENSSL),--with-ssl=$(STAGEDIR)/usr --with-ca-fallback,--without-ssl)",
     "--with-ssl=$(STAGEDIR)/usr --with-ca-fallback"),
])
replace_span("curl", r"^curl/configure:", r"^curl-clean:", curl)

# --- OpenSSL: main's backported fixes include test files that need a newer test harness;
#     the tests never ship on the router, so don't build them
sub_once("openssl-1.1.x", "\tno-aria no-sm2 no-sm3 no-sm4 \\\n",
         "\tno-aria no-sm2 no-sm3 no-sm4 no-tests \\\n")

# --- avahi 0.8 (from 386): only avahi-daemon ships, which doesn't use libevent; 386 built
#     libevent for other features (Time Machine etc.), which are removed here
sub_once("avahi", "\t\t--disable-autoipd \\\n", "\t\t--disable-autoipd --disable-libevent \\\n")

# --- wget 1.25.0: main's rule (uses the shipped configure, no autoreconf on this host)
replace_span("wget", r"^wget/Makefile\.in:", r"^wget-clean:",
             from_ref(r"^wget/Makefile\.in:", r"^wget-clean:"))

open(MK, "w").write("\n".join(src))

# --- dnsmasq 2.93 implements DNSSEC with nettle only (Merlin's OpenSSL backend patch is gone);
#     select nettle in the router's base config, as Merlin 386 does
CB = f"{lean}/release/src/router/config_base"
cb = open(CB).read()
old = "RTCONFIG_DNSSEC_OPENSSL=y\n# RTCONFIG_DNSSEC_NETTLE is not set\n"
new = "# RTCONFIG_DNSSEC_OPENSSL is not set\nRTCONFIG_DNSSEC_NETTLE=y\n"
if new not in cb:
    if cb.count(old) != 1:
        sys.exit("config_base: DNSSEC_OPENSSL block not found exactly once")
    open(CB, "w").write(cb.replace(old, new))
log.append(f"{'dnsmasq':<14} DNSSEC crypto: OpenSSL -> nettle (config_base)")
print("\n".join(log))
