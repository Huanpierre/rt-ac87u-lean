#!/bin/bash
# Prepare a firmware image for QEMU.
# Usage: 50-emu-image.sh <name> <firmware.trx>
# Output in /build/emu/<name>/: rootfs.sqsh (the firmware's own root filesystem, with the
# file-backed NVRAM shim and a tiny pre-init added), nvram.img, jffs.img, usb.img.
set -euo pipefail
NAME=$1; TRX=$2
HERE=$(cd "$(dirname "$0")" && pwd)
W=/build/emu/$NAME; K=/build/emu/keys
mkdir -p "$W" "$K"
export PATH=$PATH:/opt/brcm-arm/bin

# 1. Root filesystem out of the TRX (partition 3 offset at header bytes 20..23)
[ "$(head -c4 "$TRX")" = "HDR0" ] || { echo "not a TRX v1 image"; exit 1; }
off=$(od -An -tu4 -j20 -N4 "$TRX" | tr -d ' ')
dd if="$TRX" of="$W/fw-rootfs.sqsh" bs=64K iflag=skip_bytes skip="$off" status=none
rm -rf "$W/rootfs"; unsquashfs -q -d "$W/rootfs" "$W/fw-rootfs.sqsh" >/dev/null

# 2. Emulator additions (only these paths differ from the firmware: libnvram.so, /emu, robocfg,
#    and modprobe, which records what it is asked to load)
# (copy first: the 32-bit 2011 compiler cannot stat files on the Windows drive)
cp "$HERE/emu/nvram_emu.c" "$W/nvram_emu.c"
arm-brcm-linux-uclibcgnueabi-gcc -std=gnu99 -O2 -Wall -fPIC -shared -Wl,-soname,libnvram.so \
  -o "$W/libnvram.so" "$W/nvram_emu.c"
install -m 0555 "$W/libnvram.so" "$W/rootfs/usr/lib/libnvram.so"
install -d "$W/rootfs/nvram_emu" "$W/rootfs/emu"
install -m 0755 "$HERE/emu/init" "$W/rootfs/emu/init"
# No switch chip here: robocfg records what it is asked to do (tests read /tmp/robocfg.log), and
# "show" reports a real router's LAN VLAN as it is with hardware acceleration on (tagged on
# CPU port 8), or what a test put in /jffs/.emu-robocfg-show. The switch's tagged VLANs arrive on
# eth2 instead (51-emu-net.sh).
cat > "$W/rootfs/usr/sbin/robocfg" <<'EOS'
#!/bin/sh
if [ "$1" = show ]; then
  if [ -f /jffs/.emu-robocfg-show ]; then cat /jffs/.emu-robocfg-show
  else printf 'VLANs: BCM5301x enabled mac_check mac_hash\n   1: vlan1: 1 2 3 5 8t\n   2: vlan2: 0 8u\n'; fi
  exit 0
fi
echo "robocfg $*" >> /tmp/robocfg.log
exit 0
EOS
chmod 0755 "$W/rootfs/usr/sbin/robocfg"
# The emulator's kernel has its USB, SCSI and filesystem drivers built in, so a firmware that
# never asks for them still mounts the stick here. modprobe records what the firmware asks for
# (tests read /tmp/modprobe.log), then runs as usual. (rm first: the path is a link to busybox.)
rm -f "$W/rootfs/sbin/modprobe"
cat > "$W/rootfs/sbin/modprobe" <<'EOS'
#!/bin/sh
echo "modprobe $*" >> /tmp/modprobe.log
exec /bin/busybox modprobe "$@"
EOS
chmod 0755 "$W/rootfs/sbin/modprobe"
mksquashfs "$W/rootfs" "$W/rootfs.sqsh" -comp xz -noappend -quiet >/dev/null
echo "rootfs   $(du -h "$W/rootfs.sqsh" | cut -f1) ($(find "$W/rootfs" | wc -l) entries)"

# 3. Test credentials, generated once and kept in /build/emu/keys (never in the firmware)
[ -f "$K/id_ed25519" ] || ssh-keygen -q -t ed25519 -N '' -C emu-test -f "$K/id_ed25519"
[ -f "$K/http_passwd" ] || head -c 12 /dev/urandom | base64 | tr -d '/+=' > "$K/http_passwd"

# 4. NVRAM store (NUL-separated name=value, the shim's format) on a small ext2 disk
mkdir -p "$W/nvdir"
{ grep -vE '^\s*(#|$)' "$HERE/emu/nvram-seed.txt"
  echo "http_passwd=$(cat "$K/http_passwd")"
  echo "sshd_authkeys=$(cat "$K/id_ed25519.pub")"
} | tr '\n' '\0' > "$W/nvdir/nvram.db"
printf '\0' >> "$W/nvdir/nvram.db"
rm -f "$W/nvram.img"; mke2fs -q -t ext4 -O has_journal -d "$W/nvdir" "$W/nvram.img" 32M
echo "nvram    $(tr '\0' '\n' < "$W/nvdir/nvram.db" | grep -c =) seeded values"

# 5. JFFS flash partition (erased NAND reads as 0xFF) and a USB stick for Entware
head -c 48M /dev/zero | tr '\0' '\377' > "$W/jffs.img"
rm -f "$W/usb.img"; truncate -s 2G "$W/usb.img"; mkfs.ext4 -q -O ^metadata_csum,^64bit -L ENTWARE "$W/usb.img"
echo "disks    jffs 48M (blank flash), usb 2G ext4 'ENTWARE'"
