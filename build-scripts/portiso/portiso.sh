#!/bin/sh
# portiso: LAN port isolation for the RT-AC87U (lean firmware), set up on the web page
# LAN > Port Isolation. The chosen LAN ports go into their own switch VLAN, which is bridged into
# the LAN so their devices get an address and DNS from this router, then filtered so those
# devices reach the internet and nothing else (unless the page allows more).
#
# Settings (nvram, saved by the web page; the router restarts to apply them):
#   portiso_enable   1 = on
#   portiso_ports    LAN ports to isolate, numbered as printed on the router: "4", "3 4", ...
#   portiso_router   1 = isolated devices may also open this router's web page and SSH
#   portiso_lan      1 = isolated devices may also reach devices on the main network
#   portiso_vid      VLAN number (default 10)
#   portiso_parent   device that carries the switch's tagged VLANs (default: the one vlan1 is on)
# Shown on the page: nvram portiso_status (not saved). Logged to syslog with the tag "portiso".
#
#   portiso start   switch VLAN, VLAN device, bridge and filter rules; rc runs it when the LAN
#                   comes up and before firewall-start
#   portiso rules   the filter rules only; rc runs it after Wi-Fi restarts, which flush ebtables
# Both are safe to repeat.
#
# Isolated devices may always use: DHCP, DNS on the router (UDP and TCP), and ping the router.
# Blocked unless allowed on the page:
#   router:  every address of the router (LAN, WAN, the 5 GHz module's links 1.1.1.x and
#            169.254.x.x), multicast to it (UPnP/mDNS discovery) and IPv6
#   network: frames to and from every other LAN, Wi-Fi and guest port, and routed traffic to the
#            LAN subnet

PATH=/sbin:/usr/sbin:/bin:/usr/bin
set -f

say()    { logger -t portiso "$*"; }
status() { nvram set portiso_status="$*"; }
nv()     { nvram get "$1"; }

cmd=${1:-start}

[ "$(nv sw_mode)" = "1" ] || exit 0
if [ "$(nv portiso_enable)" != "1" ]; then
	status "Off"
	exit 0
fi

# --- settings, checked strictly ---------------------------------------------------------------
ports=""
lan1=""
for p in $(nv portiso_ports); do
	case "$p" in
	# LAN 1 is wired through the Quantenna 5 GHz module, which sits on the same switch port (5):
	# taking that port out of the LAN would cut 5 GHz Wi-Fi off, so it is never isolated
	1) lan1=1 ;;
	2|3|4) case " $ports " in *" $p "*) ;; *) ports="$ports $p" ;; esac ;;
	esac
done
ports=${ports# }
if [ -z "$ports" ]; then
	if [ -n "$lan1" ]; then
		status "Not applied: LAN 1 goes through the 5 GHz module and can't be isolated; choose LAN 2, 3 or 4"
	else
		status "Not applied: no LAN port chosen"
	fi
	exit 0
fi

vid=$(nv portiso_vid)
case "$vid" in ''|*[!0-9]*) vid=10 ;; esac
# 1 is the LAN, 2 the WAN, 4000-4002 the 5 GHz guest networks
if [ "$vid" -lt 3 ] || [ "$vid" -gt 3999 ]; then vid=10; fi
dev=vlan$vid

case "$(nv wans_dualwan)" in
*lan*) status "Not applied: a LAN port is set up as a WAN (Dual WAN)"; exit 0 ;;
esac
case "$(nv switch_stb_x)" in
''|0) ;;
*) status "Not applied: IPTV uses LAN ports (LAN > IPTV)"; exit 0 ;;
esac
# an ISP profile that tags the WAN with the same VLAN would have its vlan device bridged into the LAN
case "$(nv switch_wantag)" in
''|none) ;;
*)	for t in $(nv switch_wan0tagid) $(nv switch_wan1tagid) $(nv switch_wan2tagid); do
		if [ "$t" = "$vid" ]; then
			status "Not applied: VLAN $vid is the ISP's WAN tag (LAN > IPTV); set another portiso_vid"
			exit 0
		fi
	done ;;
esac

lanip=$(nv lan_ipaddr)
lanmask=$(nv lan_netmask)
br=$(nv lan_ifname)
[ -n "$br" ] || br=br0
allow_router=$(nv portiso_router)
allow_lan=$(nv portiso_lan)

ipv4() { case "$1" in ''|0.0.0.0|*[!0-9.]*) return 1 ;; *.*.*.*) return 0 ;; *) return 1 ;; esac; }

# one run at a time (rc can start several at once); a stale lock is ignored after 10 s
n=0
while ! mkdir /tmp/portiso.lock 2>/dev/null; do
	n=$((n + 1))
	[ $n -ge 10 ] && break
	sleep 1
done
trap 'rmdir /tmp/portiso.lock 2>/dev/null' EXIT

# --- switch, VLAN device, bridge ----------------------------------------------------------------
if [ "$cmd" = "start" ]; then
	# RT-AC87U switch ports: LAN1=5 LAN2=3 LAN3=2 LAN4=1, WAN=0. The port the router itself is on
	# (CPU port, 7 or 8) is read from the switch: rc writes 7 into vlan1ports (8 with GMAC3), but
	# with hardware acceleration (FA) on, the switch driver moves the LAN's VLAN to port 8 without
	# changing nvram (bcmrobo.c, robo_fa_imp_port_upd). A wrong CPU port would cut every LAN port
	# off from the router, so anything unexpected leaves the switch alone.
	cpu=""
	live=$(robocfg show 2>/dev/null | sed -n 's/^ *1: vlan1: *//p')
	if [ -n "$live" ]; then
		for t in $live; do
			case "$t" in
			7t|8t) cpu="$cpu ${t%t}" ;;
			7|7u|8|8u) cpu="$cpu untagged" ;;
			esac
		done
		cpu=${cpu# }
	else
		# switch not readable: do what the driver does
		case "$(nv ctf_fa_mode)" in 1|2) cpu=8 ;; esac
		[ "$(nv gmac3_enable)" = "1" ] && cpu=8
		if [ -z "$cpu" ]; then
			for t in $(nv vlan1ports); do
				case "$t" in 7\*|7t) cpu=7 ;; 8\*|8t) cpu=8 ;; esac
			done
		fi
	fi
	case "$cpu" in
	7|8) ;;
	*)
		status "Not applied: could not tell which switch port the router is on (VLAN 1: ${live:-$(nv vlan1ports)}); nothing was changed"
		say "switch CPU port unknown (VLAN 1: ${live:-$(nv vlan1ports)}); switch left alone"
		exit 1
		;;
	esac
	v1=""
	vn=""
	for l in 1 2 3 4; do
		case $l in 1) s=5 ;; 2) s=3 ;; 3) s=2 ;; 4) s=1 ;; esac
		case " $ports " in
		*" $l "*) vn="$vn $s" ;;
		*) v1="$v1 ${s}u" ;;
		esac
	done
	v1="${v1# } ${cpu}t"
	v1=${v1# }
	vn="${vn# } ${cpu}t"

	parent=$(nv portiso_parent)
	[ -n "$parent" ] || parent=$(sed -n 's/^vlan1 *| *1 *| *\([a-z0-9]*\).*/\1/p' /proc/net/vlan/config 2>/dev/null)
	[ -n "$parent" ] || parent=eth0
	case "$parent" in *[!a-z0-9]*) status "Not applied: bad portiso_parent"; exit 1 ;; esac
	if [ ! -d "/sys/class/net/$parent" ]; then
		status "Not applied: no network device $parent"
		say "no network device $parent"
		exit 1
	fi

	# ports leave the LAN's VLAN first, so for a moment they belong to neither, never to both
	if ! robocfg vlan 1 ports "$v1" >/dev/null 2>&1 || ! robocfg vlan "$vid" ports "$vn" >/dev/null 2>&1; then
		status "Not applied: the switch did not accept the VLAN"
		say "robocfg failed (vlan 1 ports $v1; vlan $vid ports $vn)"
		exit 1
	fi
	if [ ! -d "/sys/class/net/$dev" ]; then
		vconfig set_name_type VLAN_PLUS_VID_NO_PAD >/dev/null 2>&1
		vconfig add "$parent" "$vid" >/dev/null 2>&1
	fi
	if [ ! -d "/sys/class/net/$dev" ]; then
		status "Not applied: could not create $dev on $parent"
		say "vconfig add $parent $vid failed"
		exit 1
	fi
	ifconfig "$dev" up
	[ -e "/sys/class/net/$br/brif/$dev" ] || brctl addif "$br" "$dev"
fi

[ -d "/sys/class/net/$dev" ] || exit 0

# --- filter rules -------------------------------------------------------------------------------
# Frames from the isolated port to the router (and through it) pass INPUT; the rules are built in
# a new chain and swapped in, so there is no moment without them.
while ebtables -D INPUT -i "$dev" -j PISO_NEW >/dev/null 2>&1; do :; done	# from an interrupted run
ebtables -X PISO_NEW >/dev/null 2>&1
ebtables -N PISO_NEW
ebtables -P PISO_NEW RETURN
A() { ebtables -A PISO_NEW "$@"; }
A -p 0x0806 -j ACCEPT
A -p 0x0800 --ip-proto udp --ip-dport 67 -j ACCEPT
if ipv4 "$lanip"; then
	A -p 0x0800 --ip-dst "$lanip" --ip-proto udp --ip-dport 53 -j ACCEPT
	A -p 0x0800 --ip-dst "$lanip" --ip-proto tcp --ip-dport 53 -j ACCEPT
	# ping and its replies: the DHCP server pings an address before handing it out, and must
	# hear a device that already uses it
	A -p 0x0800 --ip-dst "$lanip" --ip-proto icmp -j ACCEPT
fi
if [ "$allow_router" = "1" ]; then
	ipv4 "$lanip" && A -p 0x0800 --ip-dst "$lanip" -j ACCEPT
else
	ipv4 "$lanip" && A -p 0x0800 --ip-dst "$lanip" -j DROP
	for k in wan0_ipaddr wan1_ipaddr wan0_realip_ip; do
		w=$(nv $k)
		ipv4 "$w" && A -p 0x0800 --ip-dst "$w" -j DROP
	done
	for net in 1.1.1.0/24 169.254.0.0/16 224.0.0.0/4; do
		A -p 0x0800 --ip-dst $net -j DROP
	done
	# all-ones broadcasts other than DHCP (accepted above), such as ASUS device discovery
	A -p 0x0800 --ip-dst 255.255.255.255 -j DROP
	A -p 0x86DD -j DROP
fi
if [ "$allow_lan" != "1" ] && ipv4 "$lanip" && ipv4 "$lanmask"; then
	A -p 0x0800 --ip-dst "$lanip/$lanmask" -j DROP
fi

ebtables -I INPUT -i "$dev" -j PISO_NEW
while ebtables -D INPUT -i "$dev" -j PORTISO >/dev/null 2>&1; do :; done
ebtables -X PORTISO >/dev/null 2>&1
ebtables -E PISO_NEW PORTISO

# Frames between the isolated port and every other bridge port: exactly one rule each way, never
# none while this runs
for d in -i -o; do
	have=$(ebtables -L FORWARD 2>/dev/null | grep -c -- "^$d $dev -j DROP")
	if [ "$allow_lan" != "1" ]; then
		[ "$have" -eq 0 ] && ebtables -I FORWARD $d "$dev" -j DROP
		while [ "$have" -gt 1 ]; do
			ebtables -D FORWARD $d "$dev" -j DROP
			have=$((have - 1))
		done
	else
		while ebtables -D FORWARD $d "$dev" -j DROP >/dev/null 2>&1; do :; done
	fi
done

# --- status -------------------------------------------------------------------------------------
lans=$(echo "$ports" | sed 's/ /, /g')
note=""
if grep -qs robocfg /jffs/scripts/firewall-start /jffs/scripts/services-start /jffs/scripts/init-start /jffs/scripts/nat-start; then
	note=" - note: a script in /jffs/scripts also changes the switch (robocfg); remove it, or the two will fight"
fi
[ -n "$lan1" ] && note="$note - LAN 1 left on the LAN (it goes through the 5 GHz module)"
status "Active: LAN $lans isolated (VLAN $vid)$note"
state="$ports|$vid|$allow_router|$allow_lan"
if [ "$(cat /tmp/portiso.state 2>/dev/null)" != "$state" ]; then
	echo "$state" > /tmp/portiso.state
	say "LAN $lans isolated (VLAN $vid); router access ${allow_router:-0}, main network ${allow_lan:-0}"
fi
exit 0
