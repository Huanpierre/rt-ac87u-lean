#!/bin/bash
# Boot a prepared image (50-emu-image.sh) in QEMU, in the background.
# Usage: 52-emu-run.sh <name> [stop]
# Console log: /build/emu/<name>/console.log, console socket: console.sock, monitor: monitor.sock
set -euo pipefail
NAME=$1; W=/build/emu/$NAME
KERNEL=/build/emu/linux-${KVER:-6.1.119}/arch/arm/boot/zImage   # as built by 40-emu-kernel.sh
if [ "${2:-}" = stop ]; then
  # flush the guest's disks first (as a clean power-off would), then stop QEMU
  timeout 15 ip netns exec lan ssh -i /build/emu/keys/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o ConnectTimeout=5 -o LogLevel=ERROR admin@192.168.0.1 sync >/dev/null 2>&1 || true; sleep 2
  [ -f "$W/qemu.pid" ] && kill "$(cat "$W/qemu.pid")" 2>/dev/null && echo "stopped $NAME"; rm -f "$W/qemu.pid"; exit 0
fi
[ -f "$W/qemu.pid" ] && kill -0 "$(cat "$W/qemu.pid")" 2>/dev/null && { echo "$NAME already running"; exit 0; }
rm -f "$W/console.log" "$W/console.sock" "$W/monitor.sock"
# Same CPU count and RAM as the router (2x Cortex-A9 class, 256 MB)
qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -smp 2 -m 256 \
  -kernel "$KERNEL" \
  -append "console=ttyAMA0 root=/dev/vda rootfstype=squashfs ro rootwait init=/emu/init block2mtd.block2mtd=/dev/vdc,131072,brcmnand panic=10" \
  -drive file="$W/rootfs.sqsh",if=none,format=raw,id=root,readonly=on -device virtio-blk-pci,drive=root,addr=0x4 \
  -drive file="$W/nvram.img",if=none,format=raw,id=nv -device virtio-blk-pci,drive=nv,addr=0x5 \
  -drive file="$W/jffs.img",if=none,format=raw,id=jffs -device virtio-blk-pci,drive=jffs,addr=0x6 \
  -netdev tap,id=wan,ifname=rtwan,script=no,downscript=no -device virtio-net-pci,netdev=wan,mac=52:54:00:87:00:01,addr=0x2 \
  -netdev tap,id=lan,ifname=rtlan,script=no,downscript=no -device virtio-net-pci,netdev=lan,mac=52:54:00:87:00:02,addr=0x3 \
  -netdev tap,id=work,ifname=rtwork,script=no,downscript=no -device virtio-net-pci,netdev=work,mac=52:54:00:87:00:05,addr=0x8 \
  -device usb-ehci,id=usb,addr=0x7 \
  -chardev socket,id=con,path="$W/console.sock",server=on,wait=off,logfile="$W/console.log" -serial chardev:con \
  -monitor unix:"$W/monitor.sock",server=on,wait=off \
  -display none -daemonize -pidfile "$W/qemu.pid"
echo "booting $NAME (pid $(cat "$W/qemu.pid"))"
