#!/bin/bash
# The upgrade path: flash <trx> over a router that ran <from> (stock), keeping its NVRAM, JFFS and
# USB stick (with Entware), as flashing over the real router does. First switches on, in the
# running <from> router, the stock features this build removed (as the real router may have
# them), then runs every test phase on <to>, plus the "upgrade" phase.
# Usage: 59-emu-upgrade.sh <from> <to> <trx>    e.g. 59-emu-upgrade.sh stock lean-upg /build/out/x.trx
# <from> must be the router left running by 57-emu-all.sh <from> ...
set -u
cd "$(dirname "$(readlink -f "$0")")"
FROM=$1; TO=$2; TRX=$3; K=/build/emu/keys
rsh() { ip netns exec lan ssh -i $K/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
          -o ConnectTimeout=8 -o LogLevel=ERROR admin@192.168.0.1 "$@"; }
got=$(rsh 'md5sum /sbin/rc' 2>/dev/null | cut -d' ' -f1); want=$(md5sum /build/emu/$FROM/rootfs/sbin/rc | cut -d' ' -f1)
[ "$got" = "$want" ] || { echo "ABORT: the router answering is not $FROM"; exit 1; }
rsh 'for kv in snmpd_enable=1 snmpd_wan=1 enable_webdav=1 webdav_aidisk=1 webdav_proxy=1 \
      dmz_ip=192.168.0.50 apps_dl_share=1 apps_dl_share_port_from=10001 apps_dl_share_port_to=10010 \
      bwdpi_db_enable=1 tl_enable=1 qos_enable=1 qos_type=1 preferred_lang=DE \
      wrs_protect_enable=1 TM_EULA=1; do nvram set "$kv"; done; nvram commit; sync; echo seeded' || exit 1
# a hand-written port isolation script in firewall-start (eth2 is the emulator's stand-in for eth0)
rsh 'mkdir -p /jffs/scripts; cat > /jffs/scripts/firewall-start; chmod 755 /jffs/scripts/firewall-start; sync' <<'EOS' || exit 1
#!/bin/sh
# force LAN port 4 to use the Guest Network for RT-AC87U
vconfig set_name_type VLAN_PLUS_VID_NO_PAD >/dev/null
robocfg vlan 1 ports "2u 3u 5u 8t"
robocfg vlan 10 ports "1 8t"
vconfig add eth2 10
ifconfig vlan10 up
brctl addif br0 vlan10
ebtables -t broute -I BROUTING -p IPv4 -i vlan10 --ip-dst 192.168.0.1/24 --ip-proto tcp -j DROP
ebtables -t filter -I FORWARD -i vlan10 -o ! eth0 -j DROP
ebtables -t filter -I FORWARD -i ! eth0 -o vlan10 -j DROP
EOS
# upgrade checks (the old isolation script still at work) before the switch-over to
# LAN > Port Isolation, which the portiso phase does as the instructions describe
DISKS_FROM=$FROM PHASES="main security usb entware reboot" bash 57-emu-all.sh "$TO" "$TRX"
bash 54-emu-test.sh "$TO" upgrade
bash 54-emu-test.sh "$TO" legacy
[ -x /build/emu/$TO/rootfs/usr/sbin/portiso ] && bash 54-emu-test.sh "$TO" portiso
grep -h RESULT /build/emu/$TO/test-*.txt
