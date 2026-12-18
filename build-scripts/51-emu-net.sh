#!/bin/bash
# Host-side network for the emulated router.
#   rtwan  <- router WAN (eth0). The host plays the ISP: DHCP 10.99.0.100-150, DNS, NAT out.
#   rtlan  <- router LAN (eth1, in br0). Bridged to a network namespace "lan" that plays a PC.
#   rtwork <- router eth2: VLAN 10 tagged, as the switch delivers an isolated LAN port; network
#             namespace "work" (interface work0.10) plays a PC on that port.
# Usage: 51-emu-net.sh up|down
set -u
case ${1:-up} in
up)
  ip tuntap add dev rtwan mode tap 2>/dev/null; ip link set rtwan up
  ip addr replace 10.99.0.1/24 dev rtwan
  ip tuntap add dev rtlan mode tap 2>/dev/null
  ip link add brlan type bridge 2>/dev/null
  ip link set rtlan master brlan; ip link set rtlan up; ip link set brlan up
  ip netns add lan 2>/dev/null
  if ! ip link show lanveth >/dev/null 2>&1; then
    ip link add lanveth type veth peer name lan0
    ip link set lan0 netns lan
  fi
  ip link set lanveth master brlan; ip link set lanveth up
  ip -n lan link set lo up; ip -n lan link set lan0 up
  # the LAN "PC" gets its own resolv.conf, so its DHCP client leaves the host's alone
  mkdir -p /etc/netns/lan; : > /etc/netns/lan/resolv.conf
  # Work port: an isolated LAN port as the switch hands it to the router (VLAN 10, tagged, on
  # the router's eth2), with a network namespace "work" behind it that plays a work PC
  ip tuntap add dev rtwork mode tap 2>/dev/null
  ip link add brwork type bridge 2>/dev/null
  ip link set rtwork master brwork; ip link set rtwork up; ip link set brwork up
  ip netns add work 2>/dev/null
  if ! ip link show workveth >/dev/null 2>&1; then
    ip link add workveth type veth peer name work0
    ip link set work0 netns work
  fi
  ip link set workveth master brwork; ip link set workveth up
  ip -n work link set lo up; ip -n work link set work0 up
  ip -n work link show work0.10 >/dev/null 2>&1 || ip -n work link add link work0 name work0.10 type vlan id 10
  ip -n work link set work0.10 up
  mkdir -p /etc/netns/work; : > /etc/netns/work/resolv.conf
  sysctl -qw net.ipv4.ip_forward=1
  iptables -t nat -C POSTROUTING -s 10.99.0.0/24 ! -o rtwan -j MASQUERADE 2>/dev/null ||
    iptables -t nat -A POSTROUTING -s 10.99.0.0/24 ! -o rtwan -j MASQUERADE
  iptables -C FORWARD -i rtwan -j ACCEPT 2>/dev/null || iptables -I FORWARD -i rtwan -j ACCEPT
  iptables -C FORWARD -o rtwan -j ACCEPT 2>/dev/null || iptables -I FORWARD -o rtwan -j ACCEPT
  # restart the ISP server; the old one must be gone before the new one binds port 67/53
  if [ -f /run/emu-isp.pid ]; then
    old=$(cat /run/emu-isp.pid); kill "$old" 2>/dev/null
    for _ in $(seq 50); do kill -0 "$old" 2>/dev/null || break; sleep 0.1; done
    rm -f /run/emu-isp.pid
  fi
  # upstream: public resolvers, because WSL's own DNS proxy answers UDP only and the tests
  # include DNS over TCP (only test names such as example.com are looked up)
  dnsmasq --conf-file=/dev/null --interface=rtwan --bind-interfaces --except-interface=lo \
    --no-resolv --server=1.1.1.1 --server=9.9.9.9 \
    --dhcp-range=10.99.0.100,10.99.0.150,255.255.255.0,1h \
    --dhcp-option=option:router,10.99.0.1 --dhcp-option=option:dns-server,10.99.0.1 \
    --dhcp-leasefile=/run/emu-isp.leases --pid-file=/run/emu-isp.pid \
    --log-dhcp --log-facility=/build/emu/isp-dnsmasq.log ||
    { echo "ERROR: ISP dnsmasq failed to start (see /build/emu/isp-dnsmasq.log)"; exit 1; }
  echo "network up: WAN 10.99.0.1/24 (ISP DHCP/DNS/NAT), LAN bridge brlan + netns 'lan'"
  ;;
down)
  [ -f /run/emu-isp.pid ] && kill "$(cat /run/emu-isp.pid)" 2>/dev/null; rm -f /run/emu-isp.pid
  ip netns pids lan 2>/dev/null | xargs -r kill
  ip link del lanveth 2>/dev/null; ip netns del lan 2>/dev/null
  ip netns pids work 2>/dev/null | xargs -r kill
  ip link del workveth 2>/dev/null; ip netns del work 2>/dev/null
  ip link del brwork 2>/dev/null; ip link del rtwork 2>/dev/null
  ip link del brlan 2>/dev/null; ip link del rtlan 2>/dev/null; ip link del rtwan 2>/dev/null
  iptables -t nat -D POSTROUTING -s 10.99.0.0/24 ! -o rtwan -j MASQUERADE 2>/dev/null
  iptables -D FORWARD -i rtwan -j ACCEPT 2>/dev/null; iptables -D FORWARD -o rtwan -j ACCEPT 2>/dev/null
  echo "network down"
  ;;
esac
