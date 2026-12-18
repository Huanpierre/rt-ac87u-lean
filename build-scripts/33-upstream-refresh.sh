#!/bin/bash
# Newer upstream releases than Merlin main carries, with every ASUS/Merlin/lean change kept:
#   dropbear 2026.94 -> 2026.95   (CVE-2026-146431 ECDSA signing timing leak, unix-stream forward
#                                  restrictions, -m/-c out-of-bounds read, scp fixes)
#   miniupnpd 2.3.11 -> 2.3.13    (header/Content-Length limits, RemoteHost checks, FD_SETSIZE)
# patches/*.patch were made from GPG-verified upstream tarballs (base -> new diff merged onto the
# lean directories). miniupnpd 2.3.12 changed SoapError(h, code, desc) to SoapError(h, code);
# ASUS's 21 calls with a description use SoapErrorWithDesc().
# curl stays at 8.17.0: 8.18.0 and later need OpenSSL 3, this build has OpenSSL 1.1.1w.
# Usage: 33-upstream-refresh.sh /build/merlin-lean      (idempotent)
set -euo pipefail
LEAN=${1:-/build/merlin-lean}
HERE=$(cd "$(dirname "$0")" && pwd)
R=$LEAN/release/src/router
for pkg in dropbear miniupnpd; do
  p=$(ls "$HERE"/patches/$pkg-*.patch)
  if (cd "$R/$pkg" && patch -p1 -R --dry-run -s -f < "$p" >/dev/null 2>&1); then
    echo "  $pkg: already applied"; continue
  fi
  (cd "$R/$pkg" && patch -p1 -s --no-backup-if-mismatch < "$p")
  # tracked files changed/deleted, plus the files the patch creates (diff -N marks them 1970)
  git -C "$LEAN" add -u "release/src/router/$pkg"
  grep -B1 '^+++ ' "$p" | awk '/^--- / && /1970-01-01/ {getline; print $2}' | sed 's#^[^/]*/##' |
    while read -r f; do git -C "$LEAN" add -f "release/src/router/$pkg/$f"; done
  # configure must run again; dropbear's old Makefile still lists plugin objects
  make -C "$R/$pkg" clean >/dev/null 2>&1 || true
  rm -f "$R/$pkg/config.h"
  echo "  $pkg: applied $(basename "$p")"
done
# miniupnpd's test programs are built when TESTS=1 reaches its Makefile (it does in this build);
# 2.3.13's testupnphttp.c uses unnamed parameters, which gcc 4.5 rejects. The router needs none.
python3 - "$R/Makefile" <<'PY'
import sys
p = sys.argv[1]; t = open(p, encoding="latin-1").read()
rule = "miniupnpd: $(IPTABLES) e2fsprogs miniupnpd/config.h\n"
i = t.index(rule); j = t.index("\n\n", i)
old = "$(MAKE) -C $@ -f Makefile $(PARALLEL_BUILD) \\\n"
new = "$(MAKE) -C $@ -f Makefile $(PARALLEL_BUILD) TESTS=0 \\\n"
body = t[i:j]
if new in body:
    print("  miniupnpd tests off: already applied")
else:
    assert body.count(old) >= 1, "miniupnpd make call not found"
    t = t[:i] + body.replace(old, new, 1) + t[j:]
    open(p, "w", encoding="latin-1").write(t)
    print("  miniupnpd tests off: applied")
PY
git -C "$LEAN" add release/src/router/Makefile
cd "$LEAN"
git diff --cached --quiet || git -c user.name=build -c user.email=build@localhost commit -qm \
  "RT-AC87U lean: dropbear 2026.95, miniupnpd 2.3.13 (upstream security releases, local changes kept)"
git log --oneline -1
