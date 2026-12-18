#!/bin/bash
# Add the lean_compat package (lean-compat/: stand-in libnt/libbwdpi/libsqlite3 for ASUS's
# closed binaries, see the sources) to a lean tree and build it with the router.
# Usage: 26-lean-compat.sh /build/merlin-lean
set -euo pipefail
LEAN=${1:-/build/merlin-lean}
HERE=$(cd "$(dirname "$0")" && pwd)
R=$LEAN/release/src/router
mkdir -p "$R/lean_compat"
for f in Makefile nt_compat.c bwdpi_compat.c sqlite_placeholder.c; do
  sed 's/\r$//' "$HERE/lean-compat/$f" > "$R/lean_compat/$f"
done
if ! grep -q '^obj-y += lean_compat$' "$R/Makefile"; then
  [ "$(grep -c '^obj-y += networkmap$' "$R/Makefile")" = 1 ] || { echo "networkmap obj-y line not found once"; exit 1; }
  sed -i 's/^obj-y += networkmap$/obj-y += networkmap\n# lean: stand-in libraries for closed binaries (Trend Micro, notification centre removed)\nobj-y += lean_compat/' "$R/Makefile"
fi
cd "$LEAN"
# sources only: the built .so files must not be committed (a fresh checkout would ship a stale one)
git add release/src/router/lean_compat/{Makefile,nt_compat.c,bwdpi_compat.c,sqlite_placeholder.c} release/src/router/Makefile
git diff --cached --quiet || git -c user.name=build -c user.email=build@localhost commit -qm \
  "RT-AC87U lean: stand-in libnt/libbwdpi/libsqlite3 so ASUS's closed networkmap, protect_srv etc. load"
git log --oneline -1
