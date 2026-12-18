#!/bin/bash
# Fresh disks, boot, and every test phase for one image.
# Usage: [PHASES="main ..."] 57-emu-all.sh <name> <trx>     e.g. 57-emu-all.sh lean /build/out/lean.trx
set -u
cd "$(dirname "$(readlink -f "$0")")"
sed -i "s/\r$//" 51-emu-net.sh 50-emu-image.sh 52-emu-run.sh 54-emu-test.sh emu/init emu/nvram_emu.c emu/nvram-seed.txt
# Every emulated router uses the same WAN/LAN taps: stop all of them, not just this one, or
# QEMU can't open the taps and the tests would talk to whichever router is still up
for pf in /build/emu/*/qemu.pid; do
  [ -f "$pf" ] || continue; other=$(basename "$(dirname "$pf")")
  bash 52-emu-run.sh "$other" stop
done
for _ in $(seq 30); do pgrep -x qemu-system-arm >/dev/null || break; sleep 0.5; done
pgrep -x qemu-system-arm >/dev/null && { echo "ABORT: a QEMU not started by these scripts is running"; exit 1; }
rm -f /build/emu/$1/test-*.txt /build/emu/$1/procs.txt
bash 50-emu-image.sh $1 "$2" | tail -3
# Upgrade path (DISKS_FROM=<name>): boot this image on that router's NVRAM, JFFS and USB stick,
# as flashing over an existing router does. That VM was stopped above, after a sync.
if [ -n "${DISKS_FROM:-}" ]; then
  for d in nvram.img jffs.img usb.img; do
    cp --sparse=always "/build/emu/$DISKS_FROM/$d" "/build/emu/$1/$d" || { echo "ABORT: no $d from $DISKS_FROM"; exit 1; }
  done
  echo "upgrade path: NVRAM, JFFS and USB stick taken from $DISKS_FROM"
fi
bash 51-emu-net.sh up | tail -1; pgrep -F /run/emu-isp.pid >/dev/null || { echo "ABORT: no ISP dnsmasq"; exit 1; }
bash 52-emu-run.sh $1 || { echo "ABORT: QEMU did not start"; exit 1; }
sleep 2; kill -0 "$(cat /build/emu/$1/qemu.pid 2>/dev/null)" 2>/dev/null || { echo "ABORT: QEMU exited"; exit 1; }
# first boot does the firmware's one-time "FA capability" reboot; wait for SSH after it
sleep 60
for i in $(seq 40); do timeout 8 ip netns exec lan ssh -i /build/emu/keys/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 -o LogLevel=ERROR admin@192.168.0.1 true 2>/dev/null && break
  ip netns exec lan timeout 10 dhclient -1 -pf /run/emu-lan.pid -lf /run/emu-lan.leases lan0 >/dev/null 2>&1; sleep 5; done
sleep 30
n=$(grep -a -c "Restarting system" /build/emu/$1/console.log); [ "$n" -gt 3 ] && { echo "ABORT: router rebooted $n times"; bash 52-emu-run.sh $1 stop; exit 1; }
echo "booted ($n firmware-initiated reboots)"
# make sure the router answering is this image: its /sbin/rc must be this image's
got=$(timeout 15 ip netns exec lan ssh -i /build/emu/keys/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o ConnectTimeout=5 -o LogLevel=ERROR admin@192.168.0.1 'md5sum /sbin/rc' 2>/dev/null | cut -d' ' -f1)
want=$(md5sum /build/emu/$1/rootfs/sbin/rc | cut -d' ' -f1)
[ "$got" = "$want" ] || { echo "ABORT: the router answering is not this image (rc $got, expected $want)"; exit 1; }
echo "router identity: /sbin/rc matches the $1 image, $(timeout 15 ip netns exec lan ssh -i /build/emu/keys/id_ed25519 \
  -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR admin@192.168.0.1 \
  'echo $(nvram get buildno)_$(nvram get extendno)' 2>/dev/null)"
# PHASES=... runs only those (default: all)
for ph in ${PHASES:-main security usb entware reboot legacy portiso}; do
  # Port Isolation exists only in images that have it
  [ "$ph" = portiso ] && [ ! -x /build/emu/$1/rootfs/usr/sbin/portiso ] && continue
  bash 54-emu-test.sh $1 $ph
done
grep -h RESULT /build/emu/$1/test-*.txt
