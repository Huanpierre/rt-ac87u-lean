#!/bin/bash
# Build the RT-AC87U firmware from a Merlin source tree.
# Usage: 02-build.sh <source-tree> <log-name>
#   e.g. 02-build.sh /build/merlin baseline
set -o pipefail
SRC=${1:-/build/merlin}
NAME=${2:-baseline}

# One-time host fixes the 2020-era build system expects
if [ "$(readlink -f /bin/sh)" != "/bin/bash" ]; then ln -sf bash /bin/sh; fi
[ -e /usr/bin/python ] || ln -s /usr/bin/python2 /usr/bin/python
# The 2012 cross-compiler needs its own bundled 32-bit gmp/mpfr/mpc libraries
[ -f /etc/ld.so.conf.d/brcm-arm.conf ] || echo /opt/brcm-arm/lib > /etc/ld.so.conf.d/brcm-arm.conf
ldconfig

# Toolchains go AFTER the system paths, so host tools (gcc etc.) stay the Ubuntu ones
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/brcm-arm/bin:/opt/brcm/hndtools-mipsel-linux/bin:/opt/brcm/hndtools-mipsel-uclibc/bin
export FORCE_UNSAFE_CONFIGURE=1   # we build as root inside a throwaway WSL distro

mkdir -p /build/logs
LOG=/build/logs/$NAME.log
cd "$SRC/release/src-rt-6.x.4708" || exit 1
echo "Build $NAME started $(date)" > "$LOG"
START=$(date +%s)
make rt-ac87u >> "$LOG" 2>&1
RC=$?
echo "EXIT=$RC after $(( ($(date +%s)-START)/60 )) min" >> "$LOG"
ls -l image/ >> "$LOG" 2>&1
tail -40 "$LOG"
exit $RC
