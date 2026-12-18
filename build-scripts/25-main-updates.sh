#!/bin/bash
# Second backport pass: take network-facing packages from Merlin's current main branch
# (Dec 2026) where 386.14_2's versions have since had security fixes.
# Usage: 25-main-updates.sh /build/merlin-lean /build/merlin-main
set -euo pipefail
LEAN=${1:-/build/merlin-lean}
REF=${2:-/build/merlin-main}
HERE=$(cd "$(dirname "$0")" && pwd)
R=$LEAN/release/src/router
B=$REF/release/src/router
ver() { case $1 in
  dropbear)  cat $2/dropbear/src/sysoptions.h $2/dropbear/sysoptions.h 2>/dev/null | grep -om1 'DROPBEAR_VERSION "[^"]*"' ;;
  dnsmasq)   head -1 $2/dnsmasq/VERSION ;;
  curl)      grep -om1 'LIBCURL_VERSION "[^"]*"' $2/curl/include/curl/curlver.h ;;
  miniupnpd) cat $2/miniupnpd/VERSION ;;
  zlib)      grep -om1 'ZLIB_VERSION "[^"]*"' $2/zlib/zlib.h ;;
  wget)      grep -m1 -oE "release [0-9.]+" $2/wget/NEWS ;;
esac || true; }

# 0. The reference must be a complete checkout of every package we copy (a sparse checkout
#    that was still being extended once left wget without configure and 80 other files)
for p in dropbear dnsmasq curl miniupnpd zlib wget openssl-1.1 busybox; do
  miss=$(git -C "$REF" ls-files "release/src/router/$p" | while read -r f; do [ -e "$REF/$f" ] || [ -L "$REF/$f" ] || echo x; done | wc -l)
  [ "$miss" -eq 0 ] || { echo "ERROR: $REF lacks $miss tracked files of $p - finish the checkout first"; exit 1; }
done

# 1. Whole package sources
for p in dropbear dnsmasq curl miniupnpd zlib wget; do
  old=$(ver $p $R)
  rsync -a --delete "$B/$p/" "$R/$p/"
  echo "source   $p: $old -> $(ver $p $R)"
done

# 2. OpenSSL 1.1.1w with Merlin's CVE backports made after 386.14_2
n=$(diff -rq "$R/openssl-1.1.x" "$B/openssl-1.1" | grep -vc '^Only in' || true)
rsync -a --delete "$B/openssl-1.1/" "$R/openssl-1.1.x/"
echo "source   openssl-1.1.x: $n files updated from main"

# 3. BusyBox 1.25.1 with Merlin's later security fixes (udhcpc/udhcpd, awk, ash, gunzip,
#    bunzip2, wget, ...). Keep this tree's applet selection (config_base) and top Makefile.
n=$(diff -rq --exclude=config_base "$R/busybox" "$B/busybox" | grep -vc '^Only in' || true)
rsync -a --delete --exclude=/config_base --exclude=/Makefile "$B/busybox/" "$R/busybox/"
# main's rm.c only adds an HND-model guard and needs the HND-era <rtconfig.h>: keep 384's
git -C "$LEAN" show 384.13_10:release/src/router/busybox/coreutils/rm.c > "$R/busybox/coreutils/rm.c"
echo "source   busybox: $n files updated from main (config_base, Makefile, coreutils/rm.c kept)"

# Autotools helpers must be executable (some arrive without the bit via the sparse checkout)
for p in dropbear dnsmasq curl miniupnpd zlib wget openssl-1.1.x busybox; do
  find "$R/$p" -type f \( -name configure -o -name config.sub -o -name config.guess -o -name install-sh \
    -o -name missing -o -name depcomp -o -name compile -o -name Configure \) -exec chmod +x {} +
done

# 4. Build rules
python3 "$HERE/25-main-updates.py" "$LEAN" "$REF"

# (never lowers a later lean version when re-run)
grep -qE '^EXTENDNO=10-lean([2-9]|[1-9][0-9])' "$LEAN/release/src-rt-6.x.4708/version.conf" ||
  sed -i 's/^EXTENDNO=.*/EXTENDNO=10-lean2/' "$LEAN/release/src-rt-6.x.4708/version.conf"
echo "version  384.13_10-lean2"

cd "$LEAN"
# -f: the tree's .gitignore hides generated files (configure, Makefile.in) these packages ship
git add -A -f release/src/router/{dropbear,dnsmasq,curl,miniupnpd,zlib,wget,openssl-1.1.x,busybox}
git add release/src/router/Makefile release/src-rt-6.x.4708/version.conf
git -c user.name=build -c user.email=build@localhost commit -qm \
  "RT-AC87U lean: update network packages and OpenSSL/BusyBox fixes from Merlin main ($(git -C $REF log -1 --format=%h))"
git log --oneline -1
git diff --stat HEAD~1 | tail -1
