#!/bin/bash
# Backport security-updated packages from Merlin 386.14_2 (RT-AC68U, same Broadcom ARM
# platform and toolchain) into the 384.13 RT-AC87U lean tree.
# Usage: 20-backport.sh /build/merlin-lean /build/merlin-386
set -euo pipefail
LEAN=${1:-/build/merlin-lean}
REF=${2:-/build/merlin-386}
HERE=$(cd "$(dirname "$0")" && pwd)
R=$LEAN/release/src/router
B=$REF/release/src/router

# 1. Package sources (whole directories, as released in 386.14_2)
for p in dnsmasq dropbear curl miniupnpd zlib nettle wget avahi nano e2fsprogs; do
  rsync -a --delete "$B/$p/" "$R/$p/"
  echo "source   $p <- 386.14_2"
done
# OpenSSL 1.1.1w (+ Merlin's later CVE backports) replaces 1.1.1g; keep the 384 dir name
rsync -a --delete "$B/openssl-1.1/" "$R/openssl-1.1.x/"
echo "source   openssl-1.1.x <- 386.14_2 openssl-1.1 ($(grep -m1 -oE 'OpenSSL 1\.1\.1[a-z]*' $R/openssl-1.1.x/include/openssl/opensslv.h))"
# One OpenSSL for everything: retire 1.0.2u (EOL Dec 2019)
( cd "$R" && rm -f openssl && ln -s openssl-1.1.x openssl )
echo "symlink  openssl -> openssl-1.1.x"

# 2. Build rules
python3 "$HERE/20-backport.py" "$LEAN" "$REF"

# 3. Root certificates: current Mozilla bundle (curl.se, checksum-verified by the caller)
install -m 0644 /build/cacert/cacert.pem "$R/rom/rom/etc/ssl/certs/ca-certificates.crt"
echo "ca-certs $(grep -m1 -o 'as of: .*' /build/cacert/cacert.pem)"

# 4. Version suffix, so the build is distinguishable from the official 384.13_10
# (never lowers a later lean version when re-run)
grep -q '^EXTENDNO=10-lean' "$LEAN/release/src-rt-6.x.4708/version.conf" ||
  sed -i 's/^EXTENDNO=.*/EXTENDNO=10-lean1/' "$LEAN/release/src-rt-6.x.4708/version.conf"
echo "version  384.13_10-lean1"

cd "$LEAN"
git add -A release/src/router/{dnsmasq,dropbear,curl,miniupnpd,zlib,nettle,wget,avahi,nano,e2fsprogs,openssl-1.1.x,openssl} \
  release/src/router/Makefile release/src/router/rom/rom/etc/ssl/certs/ca-certificates.crt \
  release/src-rt-6.x.4708/version.conf
git -c user.name=build -c user.email=build@localhost commit -qm \
  "RT-AC87U lean: backport security updates from 386.14_2, unify on OpenSSL 1.1.1w, current CA bundle"
git log --oneline -1
git diff --stat HEAD~1 | tail -1
