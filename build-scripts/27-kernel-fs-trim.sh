#!/bin/bash
# Lean kernel config: no HFS/HFS+ filesystem drivers. The shared kernel base config builds them
# as modules for every model with USB (Merlin only switches them off for USB-less models), so
# removing HFS="tuxera" from the RT-AC87U target still left hfs.ko and hfsplus.ko in the image.
# Usage: 27-kernel-fs-trim.sh /build/merlin-lean
set -euo pipefail
LEAN=${1:-/build/merlin-lean}
CB=$LEAN/release/src-rt-6.x.4708/linux/linux-2.6.36/config_base.6a
for opt in CONFIG_HFS_FS CONFIG_HFSPLUS_FS; do
  if grep -q "^$opt=m$" "$CB"; then
    sed -i "s/^$opt=m$/# $opt is not set/" "$CB"
    echo "kernel   $opt: m -> not set"
  else
    grep -q "^# $opt is not set$" "$CB" || { echo "$opt: unexpected state in $CB"; exit 1; }
  fi
done
cd "$LEAN"
git add "$CB"
git diff --cached --quiet || git -c user.name=build -c user.email=build@localhost commit -qm \
  "RT-AC87U lean: no HFS/HFS+ kernel modules"
git log --oneline -1
