#!/bin/bash
# Functional tests for an emulated router (52-emu-run.sh), from a LAN PC and from the WAN side.
# Usage: 54-emu-test.sh <name> [phase]
#   phase: main (default) | security | reboot | usb | entware | upgrade | legacy | portiso
set -u
NAME=$1; PHASE=${2:-main}
W=/build/emu/$NAME; K=/build/emu/keys; R=192.168.0.1
OUT=$W/test-$PHASE.txt; : > "$OUT"
pass=0; fail=0
ok()   { echo "PASS  $1${2:+  ($2)}" | tee -a "$OUT"; pass=$((pass+1)); }
bad()  { echo "FAIL  $1${2:+  ($2)}" | tee -a "$OUT"; fail=$((fail+1)); }
info() { echo "INFO  $1${2:+  $2}" | tee -a "$OUT"; }
ns()   { ip netns exec lan "$@"; }
rsh()  { ns ssh -i "$K/id_ed25519" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
            -o ConnectTimeout=8 -o LogLevel=ERROR admin@$R "$@"; }
check() { # check <name> <expected-regex> <command...>   (command runs on the host)
  local n=$1 re=$2; shift 2; local o; o=$("$@" 2>&1 | tr '\n' ' ')
  if echo "$o" | grep -qiE -- "$re"; then ok "$n" "$(echo "$o" | cut -c1-150)"
  else bad "$n" "$(echo "${o:-no output}" | cut -c1-300)"; fi; }
rcheck() { local n=$1 re=$2; shift 2; check "$n" "$re" rsh "$@"; }
mon()  { echo "$1" | socat - UNIX-CONNECT:"$W/monitor.sock" | tr -d '\r'; }
# QEMU drops a hot-plugged drive along with its device, so plugging in re-adds both. Always
# port 1: rc maps only the physical port paths of the real board (bus 1 port 1 here).
usb_plug()     { mon "drive_add 0 if=none,id=usbstick,file=$W/usb.img,format=raw" >/dev/null
                 mon "device_add usb-storage,bus=usb.0,port=1,drive=usbstick,id=usbdev" >/dev/null; }
usb_unplug()   { mon "device_del usbdev" >/dev/null; sleep 5; }
usb_plugged()  { mon "info usb" | grep -q "ID: usbdev"; }

lan_dhcp() {
  ns dhclient -r -pf /run/emu-lan.pid -lf /run/emu-lan.leases lan0 >/dev/null 2>&1
  ns timeout 40 dhclient -1 -pf /run/emu-lan.pid -lf /run/emu-lan.leases lan0 >/dev/null 2>&1
  dns=$(grep -m1 -oE 'domain-name-servers [0-9.]+' /run/emu-lan.leases | tail -1 | cut -d' ' -f2)
  echo "nameserver ${dns:-$R}" > /etc/netns/lan/resolv.conf
  check "LAN PC gets a DHCP lease from the router" "192\.168\.0\.[0-9]+" \
    sh -c "ip -n lan -4 -o addr show lan0 | awk '{print \$4}'; ip -n lan route | grep default"
  LIP=$(ip -n lan -4 -o addr show lan0 | awk '{print $4}' | cut -d/ -f1)
}

# --- isolated LAN port (VLAN 10 on eth2, a "work PC" in netns work) ------------------------------
wns() { ip netns exec work "$@"; }
web_login() {
  local auth; auth=$(printf 'admin:%s' "$(cat "$K/http_passwd")" | base64 -w0)
  ns curl -s -m 10 -c /tmp/emu-cookies -H "Referer: http://$R/Main_Login.asp" \
     --data "group_id=&action_mode=&action_script=&action_wait=5&current_page=Main_Login.asp&next_page=index.asp&login_authorization=$auth" \
     http://$R/login.cgi -o /dev/null
}
page() { ns curl -s -m 10 -b /tmp/emu-cookies -H "Referer: http://$R/index.asp" "http://$R/$1"; }
app_page_fix() {  # lines picking out 3G/4G by its page, and the Servers Center removal
  local p; p=$(page APP_Installation.asp)
  echo "$(echo "$p" | grep -c '== "Advanced_Modem_Content.asp"')" "$(echo "$p" | grep -c 'no file sharing, so no Servers Center')"
}
theme_served() {  # HTTP code of the stylesheet, whether the Network Map links it, whether it is the dark one
  echo "$(ns curl -s -o /dev/null -w '%{http_code}' -m 8 "http://$R/lean_theme.css")" \
       "$(page index.asp | grep -c 'href="/lean_theme.css"')" \
       "$(ns curl -s -m 8 "http://$R/lean_theme.css" | grep -c "modern dark theme")"
}
wireless_page() {  # "ok": the Wireless page arrived and httpd left no "x = ;" in it (an empty value stops its script)
  local p; p=$(page Advanced_Wireless_Content.asp)
  echo "$p" | grep -q 'wl_channel_list_5g' || { echo "no page"; return; }
  echo "$p" | grep -nE '[])A-Za-z0-9_]\s*=\s*;' | head -2 | cut -c1-80 | tr '\n' ' '
  echo "$p" | grep -qE '[])A-Za-z0-9_]\s*=\s*;' || echo ok
}
faq_links() {  # pages whose FAQ link setup still asks www.asus.com for a script (JSONP)
  page js/httpApi.js | grep -c 'jsonp'
}
addon_theme() {  # a page an add-on puts in /www/user (as Diversion does) gets the theme link once, opened as the
                 # menu opens it (userN.asp, a link in /www) and directly; firmware pages keep theirs
  rsh 'printf "<html><head><title>add-on</title>\n<link rel=\"stylesheet\" href=\"/user/x.css\">\n</head><body>add-on</body></html>\n" > /www/user/user9.asp'
  local a d b; a=$(page user9.asp | grep -c 'href="/lean_theme.css"'); d=$(page user/user9.asp | grep -c 'href="/lean_theme.css"')
  b=$(page Advanced_LAN_Content.asp | grep -c 'href="/lean_theme.css"')
  rsh 'rm -f /www/user/user9.asp'
  echo "addon=$a direct=$d firmware=$b"
}
client_listed() {  # the LAN PC in httpd's live client list (networkmap's shared table), as the Network Map reads it
  local mac line; mac=$(ip -n lan link show lan0 | awk '/ether/{print $2}')
  for _ in $(seq 24); do   # networkmap rescans on its own; allow two minutes
    line=$(page update_clients.asp | grep fromNetworkmapd)
    echo "$line" | grep -qi "$mac" && { echo "listed $mac"; return; }
    sleep 5
  done
  echo "not listed ($mac): $(echo "$line" | cut -c1-120)"
}
# ASUS Router app: discovery on UDP 9999 (45-discovery.py) and its own login
DISC="$(cd "$(dirname "$0")" && pwd)/emu/asus-discover.py"
disc() { ns python3 -I "$DISC" "$@"; }
app_found() {  # the app's broadcast "get info" answered with this router's details, ASUS's layout
  local mac out; mac=$(rsh 'nvram get lan_hwaddr' | tr -d '\r' | tr 'A-F' 'a-f')
  out=$(disc getinfo 255.255.255.255 3)
  if echo "$out" | grep -q "^reply from=$R len=512 svc=12 type=22 op=0x1f .*product=RT-AC87U fw=3\.0\.0\.4\.384\.13 mac=$mac sw_mode=1 mask=255\.255\.255\.0 .*magic=0x8082 .*labelmac=$mac tail=zero"; then
    echo "found $(echo "$out" | grep -o 'cap=.*aae=[0-9]*')"
  else echo "not found: $(echo "$out" | tr '\n' ' ' | cut -c1-250)"; fi
}
disc_refuses() {  # every other request: no answer, nothing run, nothing set (CVE-2014-9583's command
                  # request, ASUS's manufacturing request that sets asus_mfg, settings requests, bad packets)
  local k r out="" mfg0; mfg0=$(rsh 'nvram get asus_mfg' | tr -d '\r')
  for k in manu-cmd manu-info setinfo short long wrongsvc; do
    r=$(disc $k 255.255.255.255 1.5 | tail -1); out="$out $k:${r%% *}"
  done
  echo "$out $(rsh '[ -e /tmp/emu-discovery-pwned ] && echo ran || echo not-run; echo mfg=$(nvram get asus_mfg) pwned=$(nvram get emu_pwned)' | tr -d '\r' | tr '\n' ' ')"
  # put back what ASUS's infosvr changes (stock), so later phases run on the router's own settings
  rsh "rm -f /tmp/emu-discovery-pwned; nvram unset emu_pwned; $([ -n "$mfg0" ] && echo "nvram set asus_mfg=$mfg0" || echo 'nvram unset asus_mfg'); nvram commit" >/dev/null 2>&1
}
disc_flood() {  # 60 requests at once: at most 20 answers a second, and it still answers afterwards
  local b a; b=$(disc burst 255.255.255.255 2 | tail -1); sleep 1.5; a=$(disc getinfo 255.255.255.255 2 | tail -1)
  echo "burst=${b%% *} after=${a%% *}"
}
app_login() {  # the app's login (its user agent, no Referer, token in the JSON answer) and a status call
  local UA='asusrouter-Android-DUTUtil-1.0.0.3.58-163' auth tok
  auth=$(printf 'admin:%s' "$(cat "$K/http_passwd")" | base64 -w0)
  tok=$(ns curl -s -m 10 -A "$UA" --data "login_authorization=$auth" "http://$R/login.cgi" | grep -o '"asus_token":"[^"]*"' | cut -d'"' -f4)
  [ -n "$tok" ] || { echo "no token"; return; }
  echo "token $(ns curl -s -m 10 -A "$UA" -b "asus_token=$tok" --data 'hook=nvram_get(productid)%3Bnvram_get(buildno)' "http://$R/appGet.cgi" | tr -d '\n ')" \
    "webdavinfo=$(ns curl -s -m 10 -A "$UA" -b "asus_token=$tok" "http://$R/get_webdavInfo.asp" | grep -c "^pktInfo=\['','[^']*','255\.255\.255\.0','RT-AC87U','3\.0\.0\.4\.384\.13','1',")" \
    "without-sign-in=$(ns curl -s -m 10 -A "$UA" "http://$R/get_webdavInfo.asp" | grep -c pktInfo)"
}
wait_reboot() {  # after the router was told to restart
  sleep 20
  for _ in $(seq 40); do rsh true >/dev/null 2>&1 && break; sleep 5; done
  sleep 25
}
work_dhcp() {
  # br0 runs STP: a newly added port passes frames only once it is forwarding (state 3)
  for _ in $(seq 20); do [ "$(rsh 'cat /sys/class/net/br0/brif/vlan10/state 2>/dev/null' | tr -d '\r ')" = 3 ] && break; sleep 2; done
  wns dhclient -r -pf /run/emu-work.pid -lf /run/emu-work.leases work0.10 >/dev/null 2>&1
  rm -f /run/emu-work.leases; ip -n work addr flush dev work0.10
  wns timeout 30 dhclient -1 -pf /run/emu-work.pid -lf /run/emu-work.leases work0.10 >/dev/null 2>&1
  echo "nameserver $R" > /etc/netns/work/resolv.conf
  WIP=$(ip -n work -4 -o addr show work0.10 | awk '{print $4}' | cut -d/ -f1)
}
blocked() { "$@" >/dev/null 2>&1 && echo open || echo blocked; }
natpmp() { wns python3 -c 'import socket
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(3)
s.sendto(b"\x00\x00",("192.168.0.1",5351))
try: print("answer", len(s.recv(64)))
except Exception: print("none")'; }
# A hand-written firewall-start isolation script, the common forum recipe (LAN 4 = switch port 1 in VLAN 10). Only
# the VLAN's parent differs: eth2 here, eth0 on the router. rc sets this VLAN naming at boot there.
LEGACY='vconfig set_name_type VLAN_PLUS_VID_NO_PAD >/dev/null
robocfg vlan 1 ports "2u 3u 5u 8t"
robocfg vlan 10 ports "1 8t"
vconfig add eth2 10
ifconfig vlan10 up
brctl addif br0 vlan10
ebtables -t broute -I BROUTING -p IPv4 -i vlan10 --ip-dst 192.168.0.1/24 --ip-proto tcp -j DROP
ebtables -t filter -I FORWARD -i vlan10 -o ! eth0 -j DROP
ebtables -t filter -I FORWARD -i ! eth0 -o vlan10 -j DROP'
iso_checks() {  # $1 is added to the checks only the port isolation page gets right
  local F=$1
  work_dhcp
  check "Work PC gets an address from the router" "^192\.168\.0\.[0-9]+ ?$" echo "$WIP"
  rcheck "Router reaches the work PC (control)" " 0% packet loss" "ping -c2 -W2 $WIP"
  rcheck "Router reaches the LAN PC (control)" " 0% packet loss" "ping -c2 -W2 $LIP"
  check "Work PC can ping the router" " 0% packet loss" wns ping -c2 -W2 $R
  check "Work PC: DNS from the router" "^[0-9.]+" wns dig +short +time=3 @$R example.com A
  check "Work PC: DNS over TCP from the router$F" "^[0-9.]+" wns dig +tcp +short +time=3 +tries=1 @$R example.com A
  check "Work PC: internet" "^200" wns curl -s -o /dev/null -m 20 -w '%{http_code}' https://example.com/
  check "Work PC: router web page blocked" "^blocked" blocked wns curl -s -m 6 http://$R/Main_Login.asp
  check "Work PC: router SSH blocked" "^blocked" blocked wns timeout 6 bash -c "echo > /dev/tcp/$R/22"
  check "Work PC: 5 GHz settings file over TFTP blocked$F" "^blocked" blocked wns curl -s -m 6 tftp://$R/stateless_slave_config
  check "Work PC: NAT-PMP port mapping blocked$F" "^none" natpmp
  check "Work PC: router's device discovery not answered$F" "^0 replies" wns python3 -I "$DISC" getinfo 255.255.255.255 2
  check "Work PC can't ping the LAN PC" "^blocked" blocked wns ping -c2 -W2 $LIP
  ns python3 -m http.server 8080 --bind "$LIP" >/dev/null 2>&1 & local hs=$!; sleep 1
  check "Work PC can't open a connection to the LAN PC" "^blocked" blocked wns curl -s -m 6 http://$LIP:8080/
  check "LAN PC can't ping the work PC" "^blocked" blocked ns ping -c2 -W2 $WIP
  # what the firmware does when Wi-Fi restarts: every ebtables rule is flushed (on the router;
  # the emulator's built-in ebtables skips rc's flush, so do it here), then Wi-Fi comes back
  rsh 'ebtables -F; ebtables -t broute -F; service restart_wireless >/dev/null 2>&1' >/dev/null 2>&1; sleep 20
  check "After a Wi-Fi restart: work PC still can't reach the LAN PC$F" "^blocked" blocked wns curl -s -m 6 http://$LIP:8080/
  check "After a Wi-Fi restart: router web page still blocked$F" "^blocked" blocked wns curl -s -m 6 http://$R/Main_Login.asp
  check "After a Wi-Fi restart: work PC has internet" "^200" wns curl -s -o /dev/null -m 20 -w '%{http_code}' https://example.com/
  kill $hs 2>/dev/null
}

case $PHASE in
main)
  lan_dhcp
  check "Router answers ping on LAN" " 0% packet loss" ns ping -q -c3 -W2 $R
  check "Router DNS resolves an Internet name" "^[0-9.]+" ns dig +short +time=3 @$R example.com A
  check "Router DNS over TCP (long answers)" "^[0-9.]+" ns dig +tcp +short +time=5 +tries=1 @$R example.com A
  check "LAN PC reaches the Internet through router NAT" "^200" \
    ns curl -s -o /dev/null -m 20 -w '%{http_code}' https://example.com/
  check "Web UI login page served" "login_authorization" sh -c "ip netns exec lan curl -s -m 10 http://$R/Main_Login.asp | grep -o -m1 login_authorization"
  # web login the way the browser does it, then fetch an authenticated page
  auth=$(printf 'admin:%s' "$(cat "$K/http_passwd")" | base64 -w0)
  ns curl -s -m 10 -c /tmp/emu-cookies -H "Referer: http://$R/Main_Login.asp" \
     --data "group_id=&action_mode=&action_script=&action_wait=5&current_page=Main_Login.asp&next_page=index.asp&login_authorization=$auth" \
     http://$R/login.cgi -o /dev/null
  check "Web UI login with admin password" "asus_token" grep -o asus_token /tmp/emu-cookies
  check "Authenticated page shows firmware version" "384\.13" sh -c \
    "ip netns exec lan curl -s -m 10 -b /tmp/emu-cookies -H 'Referer: http://$R/index.asp' http://$R/Advanced_FirmwareUpgrade_Content.asp | grep -o -m1 '384\.13[_0-9a-z-]*'"
  # the emulator's 5 GHz module never answers, as on the real router for a minute or two after each boot
  check "Wireless page while the 5 GHz module isn't answering: script intact, menu drawn (page fixes)" "^ok" wireless_page
  check "FAQ links ask www.asus.com for no script (page fixes)" "^0 ?$" faq_links
  check "Network Map client list shows the LAN PC (client table fix)" "^listed" client_listed
  check "Add-on pages in /www/user (Diversion's) get the dark theme too (add-on theme fix)" "^addon=1 direct=1 firmware=1" addon_theme
  check "ASUS Router app finds the router: discovery answers with its details (app fix)" "^found " app_found
  check "...the older form of the request answered too (app fix)" "^reply from=$R len=512 .*op=0x35 info=0x12345678 product=RT-AC87U" disc ex2 255.255.255.255 3
  check "...nothing else answered, run or set: command, manufacturing, settings, bad packets (app fix)" \
    "^ manu-cmd:0 manu-info:0 setinfo:0 short:0 long:0 wrongsvc:0 not-run mfg=0? pwned= *$" disc_refuses
  check "...at most 20 answers a second, still answering after a flood (app fix)" "^burst=([1-9]|[1-3][0-9]|40) after=1 ?$" disc_flood
  check "ASUS Router app login, status call and router details (its user agent, no Referer) (app fix)" \
    '^token \{"productid":"RT-AC87U","buildno":"384\.13"\} webdavinfo=1 without-sign-in=0 *$' app_login
  web_login
  rcheck "SSH login with key (LAN)" "^[0-9]" "nvram get buildno; nvram get extendno"
  # the real router's kernel loads these as modules when rc asks; the emulator's has them built in
  # (sg: a 3G/4G stick is switched out of its CD-ROM mode only once its /dev/sg node appears)
  rcheck "USB stick and modem drivers requested at boot: usb-storage, sd_mod, sg, ext4 (USB fix)" "usb-storage sd_mod sg ext4" \
    'for m in usb-storage sd_mod sg ext4; do grep -q " $m\$" /tmp/modprobe.log && printf "%s " $m; done; echo'

  info "Versions" "$(rsh 'uname -r; dnsmasq -v | head -1; dropbear -V 2>&1 | head -1; curl -V | head -1 | cut -d" " -f1-2,5; openssl version; busybox | head -1 | cut -d" " -f1-2' 2>&1 | tr '\n' ';')"
  for p in httpd dnsmasq dropbear udhcpc wanduck watchdog networkmap miniupnpd avahi-daemon; do
    rcheck "Process running: $p" "^[0-9]+" "pidof $p"
  done
  rcheck "WAN address from ISP DHCP" "^10\.99\.0\." "nvram get wan0_ipaddr"
  rcheck "Firewall: default policy and NAT present" "MASQUERADE" "iptables -t nat -S | grep -m1 MASQUERADE"
  rcheck "JFFS mounted read-write" "/jffs" "mount | grep ' /jffs ' | grep -o -m1 '/jffs.*rw'"
  rcheck "curl HTTPS with CA bundle (Entware repo)" "^200" "curl -s -o /dev/null -m 20 -w '%{http_code}' https://bin.entware.net/armv7sf-k2.6/Packages.gz"
  rcheck "curl HTTPS with CA bundle (Diversion site)" "^(200|30[1-8])" "curl -s -o /dev/null -m 20 -w '%{http_code}' https://diversion.ch/"
  rcheck "wget HTTPS" "saved|100%" "wget -O /dev/null https://bin.entware.net/armv7sf-k2.6/Packages.gz 2>&1 | tail -2"
  # (shared-library completeness is checked on the host by 55-rootfs-check.sh)

  # Diversion-style hooks: dnsmasq.postconf + addn-hosts, services-start, cru/cron
  rsh 'mkdir -p /jffs/scripts
cat > /jffs/scripts/dnsmasq.postconf <<"EOS"
#!/bin/sh
echo "addn-hosts=/jffs/emu-blocklist" >> "$1"
EOS
echo "0.0.0.0 blocked.example.net" > /jffs/emu-blocklist
cat > /jffs/scripts/services-start <<"EOS"
#!/bin/sh
date > /tmp/emu-services-start
EOS
cat > /jffs/scripts/post-mount <<"EOS"
#!/bin/sh
echo "$1" >> /tmp/emu-post-mount
EOS
chmod 755 /jffs/scripts/*; service restart_dnsmasq >/dev/null 2>&1; sleep 4'
  check "dnsmasq.postconf hook: blocklisted name -> 0.0.0.0" "^0\.0\.0\.0 ?$" ns dig +short +time=3 @$R blocked.example.net A
  check "Non-blocked name still resolves" "^[0-9.]+" ns dig +short +time=3 @$R example.net A
  rsh 'cru a emutest "* * * * * date >> /tmp/emu-cron"' >/dev/null 2>&1
  info "waiting 70 s for cron"; sleep 70
  rcheck "cru job runs under crond" "^[1-9]" "wc -l < /tmp/emu-cron"
  rsh 'cru d emutest' >/dev/null 2>&1

  # WAN side: nothing should answer on the WAN address
  wan=$(rsh "nvram get wan0_ipaddr" 2>/dev/null)
  open=""
  for p in 21 22 23 53 80 139 443 445 515 631 873 3394 5000 8080 8200 8443 9100 9999 1723 7788 18017; do
    timeout 2 bash -c "echo > /dev/tcp/$wan/$p" 2>/dev/null && open="$open $p"
  done
  if [ -z "$open" ]; then ok "WAN side: no open TCP ports" "$wan, 21 ports probed"; else bad "WAN side: open TCP ports" "$open"; fi
  check "WAN side: device discovery (UDP 9999) not answered" "^0 replies" python3 -I "$DISC" getinfo "$wan" 2
  # UDP can't be probed reliably; services such as tftpd (Quantenna 5 GHz firmware loader)
  # bind 0.0.0.0, so the firewall's INPUT chain must end by dropping everything not allowed
  rcheck "Firewall drops other WAN input (UDP too)" "^-A INPUT -j DROP ?$" "iptables -S INPUT | tail -1"
  # connection and memory tuning (36-tuning.py; stock fails the ones marked "tuning")
  CT='echo $(cat /proc/sys/net/nf_conntrack_max) $(cat /sys/module/nf_conntrack/parameters/hashsize)'
  rcheck "Connection limit 65536, lookup table 16384 (tuning)" "^65536 16384 ?$" "$CT"
  rcheck "Fast-path TCP connections not dropped as INVALID (be_liberal) (tuning)" "^1 ?$" "cat /proc/sys/net/netfilter/nf_conntrack_tcp_be_liberal"
  rcheck "Room for 256 FTP/SIP/H.323 expectations (tuning)" "^256 ?$" "cat /proc/sys/net/netfilter/nf_conntrack_expect_max"
  rcheck "Strict memory accounting over all the RAM (overcommit 2/100) (tuning)" "^2 100 ?$" "echo \$(cat /proc/sys/vm/overcommit_memory) \$(cat /proc/sys/vm/overcommit_ratio)"
  # the router's own values, put back afterwards (stock would otherwise keep zero timeouts)
  ct0=$(rsh 'nvram get ct_max' | tr -d '\r'); tt0=$(rsh 'nvram get ct_tcp_timeout' | tr -d '\r')
  RC='service restart_conntrack >/dev/null 2>&1; sleep 4'
  rcheck "A limit above 131072 is capped (tuning)" "^131072 32768 ?$" "nvram set ct_max=200000; $RC; $CT"
  rcheck "A lower limit is kept, table follows it (tuning)" "^40000 10240 ?$" "nvram set ct_max=40000; $RC; $CT"
  rcheck "Saved all-zero TCP timeouts ignored (tuning)" "^[1-9]" \
    "nvram set ct_tcp_timeout='0 0 0 0 0 0 0 0 0 0'; $RC; cat /proc/sys/net/netfilter/nf_conntrack_tcp_timeout_established"
  # TCP timeouts (39-second-review.py): idle established 2 h 4 min, closing states shorter
  TT='cd /proc/sys/net/netfilter; echo $(cat nf_conntrack_tcp_timeout_established nf_conntrack_tcp_timeout_syn_sent nf_conntrack_tcp_timeout_time_wait nf_conntrack_tcp_timeout_fin_wait)'
  rcheck "A router on the stock TCP timeouts is moved over (tuning)" "^0 7440 60 30 60 60 10 60 30 0 / 7440 60 60 60 ?$" \
    "nvram set ct_tcp_timeout='0 2400 120 60 120 120 10 60 30 0'; $RC; echo \$(nvram get ct_tcp_timeout) / \$($TT)"
  rcheck "TCP timeouts set by hand are kept (tuning)" "^3600 ?$" \
    "nvram set ct_tcp_timeout='0 3600 120 60 120 120 10 60 30 0'; $RC; cat /proc/sys/net/netfilter/nf_conntrack_tcp_timeout_established"
  rsh "nvram set ct_max='$ct0'; nvram set ct_tcp_timeout='$tt0'; $RC; nvram commit" >/dev/null 2>&1
  rcheck "Idle connections kept 2 h 4 min, closing ones cleared sooner (tuning)" "^7440 60 60 60 ?$" "$TT"
  rcheck "Conntrack doesn't recompute every checksum (tuning)" "^0 ?$" "cat /proc/sys/net/netfilter/nf_conntrack_checksum"
  rcheck "DNS: 1000 queries may wait on the ISP at once (tuning)" "^dns-forward-max=1000 ?$" "grep '^dns-forward-max' /etc/dnsmasq.conf"
  rcheck "DNS: 10,000 names cached (tuning)" "^cache-size=10000 ?$" "grep '^cache-size' /etc/dnsmasq.conf"
  rcheck "No ICMP redirects or source routing, sent or obeyed (review)" "^0 0 0 0 0 ?$" \
    "cd /proc/sys/net/ipv4/conf; echo \$(cat all/accept_redirects all/send_redirects all/accept_source_route br0/send_redirects br0/accept_source_route)"

  # QoS removed (35-remove-qos.py; stock fails the ones marked "QoS removed"). Traffic Monitor
  # and the guest network page stay.
  web_login
  codes() { for p in "$@"; do ns curl -s -o /dev/null -m 8 -w '%{http_code} ' -b /tmp/emu-cookies \
              -H "Referer: http://$R/index.asp" "http://$R/$p"; done; }
  check "QoS, Traffic Analyzer and ROG app pages gone (QoS removed)" "^(404 ){7}$" codes QoS_EZQoS.asp QoS_Stats.asp \
    Advanced_QOSUserRules_Content.asp AdaptiveQoS_ROG.asp ajax_gettcdata.asp TrafficAnalyzer_Statistic.asp api.asp
  check "Traffic Monitor and guest network pages served" "^(200 ){4}$" codes Main_TrafficMonitor_realtime.asp \
    Main_TrafficMonitor_last24.asp Main_TrafficMonitor_daily.asp Guest_network.asp
  check "Traffic Monitor live data (update.cgi)" "netdev" ns curl -s -m 8 -b /tmp/emu-cookies \
    -H "Referer: http://$R/Main_TrafficMonitor_realtime.asp" --data 'output=netdev' http://$R/update.cgi
  check "Guest network page: no bandwidth limiter (QoS removed)" 'bw_limiter_field" style="display:none' \
    ns curl -s -m 8 -b /tmp/emu-cookies -H "Referer: http://$R/index.asp" http://$R/Guest_network.asp
  rcheck "Traffic Monitor collector running (rstats)" "^[0-9]+" "pidof rstats"
  rcheck "No tc classes on the WAN" "^0 ?$" "tc class show dev \$(nvram get wan0_ifname) 2>/dev/null | grep -c ."
  # USB Application: no AiDisk / Servers Center / Media Server for features that aren't built (38-usb-leftovers.py)
  rcheck "Web UI told file sharing, media server and add-on installer aren't built (fix)" "^3 ?$" \
    "nvram get rc_support | tr ' ' '\n' | grep -c -x -e noaidisk -e nomedia -e nodm"
  check "USB Application page: Servers Center hidden, 3G/4G found by page (fix)" "^3 1 ?$" app_page_fix
  check "Dark theme served and linked (theme)" "^200 1 1 ?$" theme_served
  # used = total - available (page cache excluded, so the figure doesn't depend on timing)
  info "Memory (kB)" "$(rsh "awk '/^MemTotal/{t=\$2} /^MemAvailable/{a=\$2} /^MemFree/{f=\$2} END{print \"used \" t-a \" free \" f \" available \" a}' /proc/meminfo")"
  info "Processes" "$(rsh 'ps | wc -l')"
  # user-space program names, for comparing images (56-compare.sh)
  rsh 'ps w' | awk 'NR>1 && $5 !~ /^\[/ {print $5}' | sed 's#.*/##; s/:$//' | sort -u > "$W/procs.txt"
  info "Root filesystem" "$(rsh "df -h / | awk 'NR==2{print \$2}'")"
  ;;
reboot)
  # On the router, rc starts hotplug2 before it loads the USB drivers, so a stick that is in
  # at power-on still arrives as a hotplug event. The emulator's drivers are built into its
  # kernel (the stick would enumerate before hotplug2 listens), so take it out across the
  # reboot and put it back once rc is up: the same event, at the same point in the boot.
  # sync first: a real reboot unmounts the stick (flushing it) before power-cycling the port
  stick=0; usb_plugged && { stick=1; rsh sync >/dev/null 2>&1; usb_unplug; }
  # flash as on a router that had QoS and a guest network speed limit on (35-remove-qos.py)
  rsh 'nvram set qos_enable=1; nvram set qos_type=0; nvram set wl0.1_bw_enabled=1; nvram commit' >/dev/null 2>&1
  rsh reboot >/dev/null 2>&1; info "rebooting router"; sleep 20
  for _ in $(seq 40); do rsh true >/dev/null 2>&1 && break; sleep 5; done
  sleep 20
  lan_dhcp
  rcheck "QoS off after boot (QoS removed)" "^0 ?$" "nvram get qos_enable"
  rcheck "Leftover QoS settings don't turn hardware NAT off (QoS removed)" "^ctf=0 lfp=0 ?$" \
    "echo ctf=\$(nvram get ctf_disable) lfp=\$(nvram get lfp_disable)"
  rsh 'nvram set qos_enable=0; nvram set wl0.1_bw_enabled=0; nvram commit' >/dev/null 2>&1
  rcheck "services-start ran at boot" "20[0-9][0-9]" "cat /tmp/emu-services-start"
  rcheck "JFFS content survived reboot" "blocked.example.net" "cat /jffs/emu-blocklist"
  check "dnsmasq.postconf applied after reboot" "^0\.0\.0\.0 ?$" ns dig +short +time=3 @$R blocked.example.net A
  rcheck "NVRAM settings survived reboot" "^192\.168\.0\.1 ?$" "nvram get lan_ipaddr"
  if [ $stick = 1 ]; then
    usb_plug; info "USB stick present at boot (re-plugged after rc start), waiting 25 s"; sleep 25
    rcheck "USB disk mounted at boot" "/tmp/mnt/ENTWARE" "mount | grep -o -m1 '/tmp/mnt/ENTWARE'"
    rcheck "post-mount hook ran at boot" "/tmp/mnt/ENTWARE" "cat /tmp/emu-post-mount"
    if rsh "[ -x /tmp/mnt/ENTWARE/entware/bin/opkg ]" >/dev/null 2>&1; then
      rcheck "Entware available at boot (/opt)" "opkg version" "/opt/bin/opkg --version"
    fi
  fi
  ;;
usb)
  usb_plugged && usb_unplug
  usb_plug
  info "USB stick plugged in, waiting 25 s"; sleep 25
  rcheck "USB disk auto-mounted" "/tmp/mnt/ENTWARE" "mount | grep -o -m1 '/tmp/mnt/ENTWARE'"
  rcheck "post-mount hook ran with mount point" "/tmp/mnt/ENTWARE" "cat /tmp/emu-post-mount"
  rcheck "USB filesystem writable" "^ok ?$" "touch /tmp/mnt/ENTWARE/.emu && rm /tmp/mnt/ENTWARE/.emu && echo ok"
  ;;
security)
  # Fixes from the reviews. On stock, the ones marked (fix) are expected to fail.
  lan_dhcp
  rsh 'curl -s -o /dev/null -m 20 https://bin.entware.net/armv7sf-k2.6/Packages.gz
wget -q -O /dev/null https://bin.entware.net/armv7sf-k2.6/Packages.gz' >/dev/null 2>&1
  rcheck "No curl/wget call logs on JFFS" "^none ?$" "ls /jffs/curllst /jffs/wglst 2>/dev/null || echo none"
  rcheck "curl built with zlib" "zlib/" "curl -V | head -1"
  rcheck "curl --compressed download" "^200" "curl -s --compressed -o /dev/null -m 20 -w '%{http_code}' https://example.com/"
  rcheck "avahi: wide-area DNS-SD off (fix)" "enable-wide-area=no" "grep -h enable-wide-area /tmp/avahi/avahi-daemon.conf"
  rcheck "LLTD responder (closed lld2d) not running (fix)" "^none ?$" "pidof lld2d || echo none"

  # httpd: malformed %-escapes before login (CVE-2022-26376) must not take it down
  pid=$(rsh 'pidof httpd' 2>/dev/null | tr -d ' \r\n')
  for q in '%' '%4' '%zz%' '%%%%' 'a%2'; do ns curl -s -m 5 -o /dev/null "http://$R/Main_Login.asp?x=$q"; done
  ns curl -s -m 5 -o /dev/null -H "Referer: http://$R/Main_Login.asp" --data 'login_authorization=%' http://$R/login.cgi
  sleep 2
  rcheck "httpd survives malformed %-escapes before login" "^${pid:-none} ?$" "pidof httpd"
  check "Login page still served after them" "login_authorization" sh -c "ip netns exec lan curl -s -m 10 http://$R/Main_Login.asp | grep -o -m1 login_authorization"
  # before login: a Content-Length above 2^31 went negative and hung the server draining it
  ns timeout 6 bash -c "exec 3<>/dev/tcp/$R/80; printf 'POST /apply.cgi HTTP/1.0\r\nContent-Length: 4294967295\r\n\r\n' >&3; sleep 2" >/dev/null 2>&1
  check "Web UI answers right after a huge Content-Length (pre-login DoS) (fix)" "login_authorization" sh -c \
    "ip netns exec lan curl -s -m 8 http://$R/Main_Login.asp | grep -o -m1 login_authorization"
  # before login: a request that promises a body and never sends it used to hold the
  # single-threaded web server 5 s per promised byte (here 100000 bytes: almost 6 days)
  ns bash -c "exec 3<>/dev/tcp/$R/80; printf 'POST /apply.cgi HTTP/1.1\r\nHost: $R\r\nContent-Length: 100000\r\n\r\n' >&3; sleep 47" >/dev/null 2>&1 &
  hold=$!; sleep 12
  check "Web UI answers while a client holds back a promised request body (pre-login DoS) (review)" "login_authorization" sh -c \
    "ip netns exec lan curl -s -m 10 http://$R/Main_Login.asp | grep -o -m1 login_authorization"
  kill $hold 2>/dev/null; pkill -f "^sleep 47$" 2>/dev/null; sleep 3
  sleep 1; pid=$(rsh 'pidof httpd' 2>/dev/null | tr -d ' \r\n')
  # after login: format specifiers in a logged value (CVE-2023-35086, detwan.cgi)
  auth=$(printf 'admin:%s' "$(cat "$K/http_passwd")" | base64 -w0)
  ns curl -s -m 10 -c /tmp/emu-cookies -D "$W/login-headers.txt" -H "Referer: http://$R/Main_Login.asp" \
     --data "group_id=&action_mode=&action_script=&action_wait=5&current_page=Main_Login.asp&next_page=index.asp&login_authorization=$auth" \
     http://$R/login.cgi -o /dev/null
  # cross-site request forgery: with SameSite=Strict a browser never sends the session cookie
  # on a request another web site starts (a link, form or image pointing at the router)
  check "Login cookie never sent on requests from other sites (SameSite=Strict) (review)" "SameSite=Strict" \
    grep -o -m1 "SameSite=Strict" "$W/login-headers.txt"
  ns curl -s -m 10 -b /tmp/emu-cookies -H "Referer: http://$R/index.asp" \
     "http://$R/detwan.cgi?action_mode=%25s%25s%25s%25s%25n%25n" -o /dev/null
  sleep 2
  rcheck "httpd survives format specifiers in a logged value" "^${pid:-none} ?$" "pidof httpd"
  # fixed: logged as typed; unfixed: syslog() expands the %s/%n (reads and writes the stack)
  rcheck "Logged value not used as a format (CVE-2023-35086) (fix)" "detwan_cgi: \[%s%s%s%s%n%n\]" \
    "grep -m1 'do_detwan_cgi: \[' /tmp/syslog.log"
  # one GET (no referer check) switched on web access from the WAN: a forged link was enough
  saved=$(rsh 'for v in misc_http_x http_enable ddns_enable_x ddns_hostname_x ddns_server_x; do echo "nvram set $v=\"$(nvram get $v)\";"; done' 2>/dev/null | tr -d '\r')
  ns curl -s -m 10 -b /tmp/emu-cookies "http://$R/enable_remote_control.cgi" -o /dev/null
  sleep 3
  rcheck "One request can't open the web UI to the WAN (enable_remote_control.cgi) (review)" "^0 ?$" "nvram get misc_http_x"
  rsh "$saved nvram commit; [ \"\$(pidof httpd)\" ] || service start_httpd" >/dev/null 2>&1
  rsh 'service "restart_ddns;restart_httpd" >/dev/null 2>&1; sleep 4' >/dev/null 2>&1
  web_login
  # the Feedback page's archive (system log, configuration) was served without login
  rsh 'echo emu-fb-marker > /tmp/fb_data.tgz.gz' >/dev/null 2>&1
  check "Feedback archive not served without login (review)" "^refused ?$" sh -c \
    "ip netns exec lan curl -s -m 8 http://$R/fb_data.tgz.gz | grep -q emu-fb-marker && echo served || echo refused"
  check "...and still served after login" "^served ?$" sh -c \
    "ip netns exec lan curl -s -m 8 -b /tmp/emu-cookies -H 'Referer: http://$R/index.asp' http://$R/fb_data.tgz.gz | grep -q emu-fb-marker && echo served || echo refused"
  rsh 'rm -f /tmp/fb_data.tgz.gz' >/dev/null 2>&1
  # after login (or a restored settings file): bandwidth-limiter rates reach a shell script
  m1=$(rsh 'iptables -t mangle -S | md5sum' 2>/dev/null | tr -d '\r')
  rsh 'nvram set qos_enable=1; nvram set qos_type=2; nvram set qos_bw_rulelist="<1>192.168.0.50>1;touch /tmp/emu-pwned;>100>0"
service restart_qos >/dev/null 2>&1; sleep 8' >/dev/null 2>&1
  rcheck "Bandwidth-limiter rule cannot run commands (CVE-2023-39780) (fix)" "^ok ?$" "[ -e /tmp/emu-pwned ] && echo injected || echo ok"
  rcheck "restart_qos leaves the firewall's mangle table alone (QoS removed)" "^${m1:-none} ?$" "iptables -t mangle -S | md5sum"
  rsh 'nvram set qos_enable=0; nvram set qos_type=0; nvram set qos_bw_rulelist=""; rm -f /tmp/emu-pwned
service restart_qos >/dev/null 2>&1; sleep 3' >/dev/null 2>&1

  # UPnP (miniupnpd 2.3 in lean): a LAN PC maps a port while the WAN address is private
  # (10.99.0.x here, like double NAT or 4G), as stock's 2.1 allowed
  me=$(ip -n lan -4 -o addr show lan0 | awk '{print $4}' | cut -d/ -f1)
  loc=$(ns python3 -c 'import socket
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(4)
s.sendto(b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: urn:schemas-upnp-org:service:WANIPConnection:1\r\n\r\n",("239.255.255.250",1900))
print(s.recv(4000).decode(errors="replace"))' 2>&1 | grep -i -m1 '^location:')
  uport=$(echo "$loc" | grep -oE ':[0-9]+/' | head -1 | tr -d ':/')
  soap() { ns curl -s -m 10 -H 'Content-Type: text/xml; charset="utf-8"' \
    -H "SOAPAction: \"urn:schemas-upnp-org:service:WANIPConnection:1#$1\"" \
    --data "<?xml version=\"1.0\"?><s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body><u:$1 xmlns:u=\"urn:schemas-upnp-org:service:WANIPConnection:1\">$2</u:$1></s:Body></s:Envelope>" \
    "http://$R:$uport/ctl/IPConn"; }
  info "UPnP" "${loc:-no SSDP answer}"
  soap AddPortMapping "<NewRemoteHost></NewRemoteHost><NewExternalPort>45555</NewExternalPort><NewProtocol>TCP</NewProtocol><NewInternalPort>45555</NewInternalPort><NewInternalClient>$me</NewInternalClient><NewEnabled>1</NewEnabled><NewPortMappingDescription>emu</NewPortMappingDescription><NewLeaseDuration>0</NewLeaseDuration>" > "$W/upnp-add.txt" 2>&1
  rcheck "UPnP: LAN PC maps a port (private WAN address)" "45555" "iptables -t nat -S VUPNP | grep -m1 45555"
  soap DeletePortMapping "<NewRemoteHost></NewRemoteHost><NewExternalPort>45555</NewExternalPort><NewProtocol>TCP</NewProtocol>" >/dev/null 2>&1
  # a port-range forward rule must not stop miniupnpd 2.3 (it rejects a:b in its deny lines)
  rsh 'nvram set vts_enable_x=1; nvram set vts_rulelist="<emu>45000:45010>192.168.0.50>>TCP>"; service restart_upnp >/dev/null 2>&1; sleep 6' >/dev/null 2>&1
  rcheck "UPnP keeps running with a port-range forward rule" "^[0-9]+" "pidof miniupnpd"
  rcheck "UPnP config has the range as a-b (fix)" "deny 45000-45010" "grep -m1 'deny 4500' /etc/upnp/config"
  rsh 'nvram set vts_enable_x=0; nvram set vts_rulelist=""; service restart_upnp >/dev/null 2>&1; sleep 3' >/dev/null 2>&1

  # Quantenna TFTP server: boot files still served, settings and boot files not overwritable,
  # reads of the settings (5 GHz passphrase) logged
  check "TFTP: Quantenna boot files still served" "^[1-9][0-9]{4,} ?$" sh -c \
    "ip netns exec lan curl -s -m 8 tftp://$R/u-boot.bin -o $W/ub.bin; stat -c %s $W/ub.bin"
  echo "emu-overwrite-7f3a" > "$W/evil.txt"
  ns curl -s -m 8 -T "$W/evil.txt" tftp://$R/u-boot.bin >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://$R/stateless_slave_config >/dev/null 2>&1
  rcheck "TFTP: boot files and 5 GHz settings can't be overwritten (fix)" "^ok ?$" \
    "grep -l emu-overwrite-7f3a /tmp/u-boot.bin /tmp/stateless_slave_config 2>/dev/null || echo ok"
  ns curl -s -m 8 -T "$W/evil.txt" tftp://$R/emu-new.txt >/dev/null 2>&1
  rcheck "TFTP: LAN hosts can't write files into /tmp (CVE-2023-47678) (fix)" "^ok ?$" \
    "[ -e /tmp/emu-new.txt ] && echo written || echo ok"
  # the Quantenna module's own subnet may still upload (rc keeps its bootcfg.tgz as a backup)
  ip -n lan addr add 1.1.1.2/24 dev lan0
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/bootcfg.tgz >/dev/null 2>&1
  ip -n lan addr del 1.1.1.2/24 dev lan0
  rcheck "TFTP: uploads from the module's subnet still accepted" "emu-overwrite-7f3a" "cat /tmp/bootcfg.tgz"
  rsh 'rm -f /tmp/bootcfg.tgz /tmp/emu-new.txt' >/dev/null 2>&1
  ns curl -s -m 8 tftp://$R/stateless_slave_config -o /dev/null >/dev/null 2>&1
  rcheck "TFTP: reads of the 5 GHz settings are logged (fix)" "read by 192\.168\.0\." \
    "grep -m1 'stateless_slave_config read by' /tmp/syslog.log"
  # second review (39): only the module's boot files for everyone; never the saved configuration
  # (Administration > Save setting leaves it in /tmp) or the log; no link-following writes
  served() { ns curl -s -m 6 "tftp://$1/$2" -o /dev/null 2>/dev/null && echo served || echo refused; }
  rsh 'echo "http_passwd=emu-secret" > /tmp/settings' >/dev/null 2>&1
  check "TFTP: saved configuration (with the router password) not readable (review)" "^refused ?$" served $R settings
  check "TFTP: system log not readable (review)" "^refused ?$" served $R syslog.log
  check "TFTP: other files in /tmp not readable from the LAN (review)" "^refused ?$" served $R resolv.conf
  check "TFTP: 5 GHz boot files still served to everyone" "^served served ?$" sh -c \
    "echo \$(ip netns exec lan curl -s -m 6 tftp://$R/u-boot.bin -o /dev/null && echo served || echo refused) \$(ip netns exec lan curl -s -m 6 tftp://$R/start-stateless-slave -o /dev/null && echo served || echo refused)"
  ip -n lan addr add 1.1.1.2/24 dev lan0
  check "TFTP: the module's subnet can still read its other files" "^served ?$" served 1.1.1.1 resolv.conf
  check "TFTP: ...but not the saved configuration (review)" "^refused ?$" served 1.1.1.1 settings
  rsh 'ln -sf /jffs/emu-link-target /tmp/emu-link' >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/emu-link >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/settings >/dev/null 2>&1
  # any LAN device can take a module-subnet address: it may add files, but not replace the
  # router's own (resolv, firewall rule files); the module's own uploads still replace theirs
  rsh 'echo router-made > /tmp/emu-router-file; echo old-log > /tmp/run_script.log; rm -f /tmp/emu-added' >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/emu-router-file >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/run_script.log >/dev/null 2>&1
  ns curl -s -m 8 -T "$W/evil.txt" tftp://1.1.1.1/emu-added >/dev/null 2>&1
  rsh 'echo emu-fb-marker > /tmp/fb_data.tgz.gz' >/dev/null 2>&1
  check "TFTP: the Feedback archive not readable, even from the module's subnet (review)" "^refused ?$" served 1.1.1.1 fb_data.tgz.gz
  ip -n lan addr del 1.1.1.2/24 dev lan0
  rcheck "TFTP: uploads can't replace a file the router made (review)" "^router-made ?$" "cat /tmp/emu-router-file"
  rcheck "TFTP: the module's own uploads still replace and add files" "^emu-overwrite-7f3a emu-overwrite-7f3a ?$" \
    "echo \$(cat /tmp/run_script.log /tmp/emu-added)"
  rsh 'rm -f /tmp/emu-router-file /tmp/run_script.log /tmp/emu-added /tmp/fb_data.tgz.gz' >/dev/null 2>&1
  rcheck "TFTP: uploads don't follow links out of /tmp or replace the configuration (review)" "^ok ?$" \
    "{ [ -e /jffs/emu-link-target ] || grep -q emu-overwrite /tmp/settings; } && echo written || echo ok"
  rsh 'rm -f /tmp/emu-link /jffs/emu-link-target /tmp/settings' >/dev/null 2>&1
  # guest networks get this ebtables rule from rc (no Wi-Fi here): try the same rule on the LAN
  # port to show it stops TFTP and nothing else
  port=$(rsh 'ls /sys/class/net/br0/brif | head -1' 2>/dev/null | tr -d '\r\n')
  rule="INPUT -i $port -p ipv4 --ip-proto udp --ip-dport 69 -j DROP"
  rsh "ebtables -A $rule" >/dev/null 2>&1
  check "Guest TFTP rule (tried on LAN port $port) blocks TFTP" "^blocked ?$" sh -c \
    "ip netns exec lan curl -s -m 6 tftp://$R/u-boot.bin -o /dev/null && echo served || echo blocked"
  check "...and leaves DNS working" "^[0-9.]+" ns dig +short +time=3 @$R example.com A
  rsh "ebtables -D $rule" >/dev/null 2>&1
  check "...and TFTP is back once it is removed" "^served ?$" sh -c \
    "ip netns exec lan curl -s -m 6 tftp://$R/u-boot.bin -o /dev/null && echo served || echo blocked"
  # last, as it stops stock's server: one malformed datagram used to end it (rc starts it only
  # once, and the 5 GHz module needs it again after a reset)
  ns bash -c "printf 'XX-not-tftp' > /dev/udp/$R/69; printf '\001' > /dev/udp/$R/69" 2>/dev/null; sleep 1
  check "TFTP: a malformed packet doesn't stop the server (review)" "^served ?$" served $R u-boot.bin
  ;;
flash)
  # Upload an image on the running router's own Administration > Firmware Upgrade page, as the
  # user will (run on the stock router: TRX=<image> 54-emu-test.sh stock flash). Once httpd has
  # accepted an image, the first thing it runs is /sbin/ejusb, before it asks rc to stop services
  # and write the flash. A stand-in ejusb records the acceptance and stops httpd right there, so
  # nothing is written; a refused image gets the error page and leaves no record.
  [ -n "${TRX:-}" ] && [ -f "$TRX" ] || { echo "flash phase needs TRX=<image.trx>"; exit 1; }
  rcheck "Enough free memory that httpd checks the image without stopping services first" "^ok ?$" \
    "[ \$(awk '/MemFree/{print \$2}' /proc/meminfo) -gt 120000 ] && echo ok || awk '/MemFree/' /proc/meminfo"
  rsh 'grep -q " /sbin " /proc/mounts || { mkdir -p /tmp/sbin.g && cp -a /sbin/. /tmp/sbin.g/ && rm -f /tmp/sbin.g/ejusb &&
printf "%s\n" "#!/bin/sh" "[ \"\$(cat /proc/\$PPID/comm)\" = httpd ] || exit 0" \
  "echo \"accepted \$(wc -c < /tmp/linux.trx)\" >> /tmp/emu-flash.log" "rm -f /tmp/linux.trx; kill -9 \$PPID" > /tmp/sbin.g/ejusb &&
chmod 755 /tmp/sbin.g/ejusb && mount -o bind /tmp/sbin.g /sbin; }; rm -f /tmp/emu-flash.log' >/dev/null 2>&1
  rcheck "Stand-in for the step after acceptance in place" "accepted" "cat /sbin/ejusb"
  upload() {  # <image> -> "refused" when httpd answers with its error page (UpdateError.asp's
              # content, "Invalid Firmware Upload"), then what the stand-in recorded. httpd checks
              # the image after the upload ends (a CRC over 17 MB is slow on the emulated CPU), so
              # wait up to a minute for either outcome rather than a fixed 2 s
    rsh 'rm -f /tmp/emu-flash.log; pidof httpd >/dev/null || { service start_httpd >/dev/null 2>&1; sleep 4; }' >/dev/null 2>&1
    web_login; rm -f "$W/upload.html"
    ns curl -s -m 180 -b /tmp/emu-cookies -H 'Expect:' -H "Referer: http://$R/Advanced_FirmwareUpgrade_Content.asp" \
      --form-string current_page=Advanced_FirmwareUpgrade_Content.asp --form-string next_page= \
      --form-string action_mode= --form-string action_script= --form-string action_wait= \
      --form-string preferred_lang=EN --form-string firmver=3.0.0.4 \
      -F "file=@$1;type=application/octet-stream" "http://$R/upgrade.cgi" -o "$W/upload.html" 2>/dev/null
    for _ in $(seq 30); do
      grep -q 'Invalid Firmware Upload' "$W/upload.html" 2>/dev/null && break
      [ -n "$(rsh 'cat /tmp/emu-flash.log 2>/dev/null' | tr -d '\r')" ] && break
      sleep 2
    done
    sleep 2
    echo "$(grep -q 'Invalid Firmware Upload' "$W/upload.html" 2>/dev/null && echo refused)" \
         "$(rsh 'cat /tmp/emu-flash.log 2>/dev/null' | tr -d '\r')"
  }
  size=$(stat -c %s "$TRX")
  check "Stock upgrade page accepts the image (all $size bytes received)" "^ *accepted $size ?$" upload "$TRX"
  cp "$TRX" "$W/damaged.trx"; printf '\377' | dd of="$W/damaged.trx" bs=1 seek=$((size / 2)) conv=notrunc 2>/dev/null
  check "...and refuses a copy with one byte changed (error page, nothing accepted)" "^refused *$" upload "$W/damaged.trx"
  rcheck "...saying why (upgrade_fw_status set, the upload deleted)" "^[1-9] gone ?$" \
    "echo \$(nvram get upgrade_fw_status) \$([ -e /tmp/linux.trx ] && echo left || echo gone)"
  rm -f "$W/damaged.trx"
  rsh 'umount /sbin; rm -rf /tmp/sbin.g /tmp/emu-flash.log /tmp/linux.trx; nvram unset upgrade_fw_status; pidof httpd >/dev/null || service start_httpd' >/dev/null 2>&1
  sleep 4
  rcheck "Router back as it was (real /sbin, web server running)" "^[0-9]+ ok ?$" \
    "echo \$(pidof httpd) \$([ -e /sbin/ejusb ] && ! grep -q accepted /sbin/ejusb && echo ok)"
  ;;
upgrade)
  # Lean booted on a stock router's disks with the removed features switched on there
  # (59-emu-upgrade.sh). The emulator's NVRAM saves every set at once, so "not committed"
  # (stock values left in flash on the real router) is not something this can show.
  lan_dhcp
  rcheck "Stock JFFS scripts carried over" "dnsmasq.postconf" "ls /jffs/scripts"
  rcheck "Stock NVRAM carried over (seeded DMZ host)" "^192\.168\.0\.50 ?$" "nvram get dmz_ip"
  rcheck "No WAN SNMP rule from stock's SNMP setting" "^0 ?$" "iptables -S INPUT | grep -c '161:162'"
  rcheck "No AiCloud WAN redirect from stock's setting" "^0 ?$" "iptables -t nat -S | grep -c -- '--dport 8082'"
  rcheck "No Download Master WAN rules from stock's setting" "^0 ?$" "iptables -S INPUT | grep -c -- '--dport 6881'"
  rcheck "Stock's Adaptive QoS switched off, not half-on" "^0 0 ?$" "echo \$(nvram get qos_enable) \$(nvram get qos_type)"
  rcheck "Traffic Analyzer leftovers ignored (no hour_monitor)" "^none ?$" "pidof hour_monitor || echo none"
  rcheck "Language back to English (only EN.dict ships)" "^EN ?$" "nvram get preferred_lang"
  rcheck "Stock's 300000 connection limit moved to 65536" "^65536 65536 ?$" "echo \$(nvram get ct_max) \$(cat /proc/sys/net/nf_conntrack_max)"
  check "Web UI login page served" "login_authorization" sh -c "ip netns exec lan curl -s -m 10 http://$R/Main_Login.asp | grep -o -m1 login_authorization"
  p1=$(rsh 'pidof httpd dnsmasq miniupnpd' 2>/dev/null | tr -d '\r'); sleep 45
  rcheck "httpd, dnsmasq, miniupnpd not restarting (same PIDs over 45 s)" "^${p1:-none} ?$" "pidof httpd dnsmasq miniupnpd"
  # the hand-written port isolation script came along in firewall-start (59-emu-upgrade.sh puts it there)
  work_dhcp
  check "Old firewall-start isolation still works: work PC has internet" "^200" wns curl -s -o /dev/null -m 20 -w '%{http_code}' https://example.com/
  check "Old firewall-start isolation still works: router web page blocked" "^blocked" blocked wns curl -s -m 6 http://$R/Main_Login.asp
  check "Old firewall-start isolation still works: LAN PC unreachable" "^blocked" blocked wns ping -c2 -W2 $LIP
  ;;
legacy)
  # The hand-written isolation script, run once as firewall-start would
  lan_dhcp
  usb_plugged && { rsh sync >/dev/null 2>&1; usb_unplug; }
  rsh "$LEGACY" >/dev/null 2>&1
  iso_checks " (fix)"
  ;;
portiso)
  # LAN > Port Isolation, used through the web page as a user would. eth2 stands in for the
  # switch's VLAN device parent here (eth0 on the router, found automatically).
  lan_dhcp
  usb_plugged && { rsh sync >/dev/null 2>&1; usb_unplug; }
  rsh 'nvram set portiso_parent=eth2; nvram commit' >/dev/null 2>&1
  # switching over from the old script (upgrade path): it goes, as the instructions say
  rsh 'grep -qs robocfg /jffs/scripts/firewall-start && mv /jffs/scripts/firewall-start /jffs/scripts/firewall-start.old' >/dev/null 2>&1
  web_login
  check "Port Isolation page served" "Isolate LAN ports" sh -c \
    "ip netns exec lan curl -s -m 10 -b /tmp/emu-cookies -H 'Referer: http://$R/index.asp' http://$R/Advanced_PortIsolation_Content.asp | grep -o -m1 'Isolate LAN ports'"
  check "Port Isolation tab in the LAN menu" "Advanced_PortIsolation_Content" sh -c \
    "ip netns exec lan curl -s -m 10 -b /tmp/emu-cookies -H 'Referer: http://$R/index.asp' http://$R/require/modules/menuTree.js | grep -o -m1 'Advanced_PortIsolation_Content'"
  ns curl -s -m 10 -b /tmp/emu-cookies -H "Referer: http://$R/Advanced_PortIsolation_Content.asp" \
     --data "current_page=Advanced_PortIsolation_Content.asp&next_page=Advanced_PortIsolation_Content.asp&action_mode=apply&action_script=reboot&action_wait=5&portiso_enable=1&portiso_ports=4&portiso_router=0&portiso_lan=0" \
     http://$R/start_apply.htm -o /dev/null
  info "Port isolation saved on the page (LAN 4), router restarting"; wait_reboot
  lan_dhcp
  rcheck "Settings saved by the page" "^1 4 0 0 ?$" "echo \$(nvram get portiso_enable) \$(nvram get portiso_ports) \$(nvram get portiso_router) \$(nvram get portiso_lan)"
  rcheck "Switch: LAN 4 taken out of the LAN's VLAN" "vlan 1 ports 5u 3u 2u 8t" "cat /tmp/robocfg.log"
  rcheck "Switch: LAN 4 in VLAN 10, CPU port tagged" "vlan 10 ports 1 8t" "cat /tmp/robocfg.log"
  rcheck "VLAN 10 bridged into the LAN" "vlan10" "ls /sys/class/net/br0/brif"
  web_login
  check "Page shows it active" "Active: LAN 4 isolated" sh -c \
    "ip netns exec lan curl -s -m 10 -b /tmp/emu-cookies -H 'Referer: http://$R/index.asp' http://$R/Advanced_PortIsolation_Content.asp | grep -o -m1 'Active: LAN 4 isolated'"
  rcheck "Logged once" "^1 ?$" "grep -c 'portiso: LAN 4 isolated' /tmp/syslog.log"
  rcheck "Status warns while an old robocfg script is in /jffs/scripts" "also changes the switch" \
    "echo '# robocfg vlan 10' > /jffs/scripts/nat-start; /usr/sbin/portiso rules; nvram get portiso_status; rm -f /jffs/scripts/nat-start; /usr/sbin/portiso rules"
  iso_checks ""
  rsh 'service restart_firewall >/dev/null 2>&1; sleep 6; service restart_firewall >/dev/null 2>&1; sleep 6' >/dev/null 2>&1
  rcheck "One copy of each rule after firewall restarts" "^1 1 1 ?$" \
    "echo \$(ebtables -L FORWARD | grep -c -- '^-i vlan10 -j DROP') \$(ebtables -L FORWARD | grep -c -- '^-o vlan10 -j DROP') \$(ebtables -L INPUT | grep -c PORTISO)"
  check "After firewall restarts: work PC can't ping the LAN PC" "^blocked" blocked wns ping -c2 -W2 $LIP
  check "After firewall restarts: router web page blocked" "^blocked" blocked wns curl -s -m 6 http://$R/Main_Login.asp
  check "After firewall restarts: work PC has internet" "^200" wns curl -s -o /dev/null -m 20 -w '%{http_code}' https://example.com/
  # Which switch port the router is on, as the switch reports it (robocfg show; the emulator's
  # stand-in reports /jffs/.emu-robocfg-show if present). A wrong one would cut the whole LAN off.
  cpucase() {  # <vlan1 as the switch shows it, or "" if it can't be read> <nvram settings>
    rsh "if [ -n '$1' ]; then printf '   1: vlan1: %s\n' '$1'; fi > /jffs/.emu-robocfg-show; $2
: > /tmp/robocfg.log; /usr/sbin/portiso start; grep -o 'vlan 1 ports.*' /tmp/robocfg.log || nvram get portiso_status"; }
  fa0=$(rsh 'nvram get ctf_fa_mode' | tr -d '\r'); g0=$(rsh 'nvram get gmac3_enable' | tr -d '\r')
  v0=$(rsh 'nvram get vlan1ports' | tr -d '\r')
  check "CPU port 7 when the switch says so" "^vlan 1 ports 5u 3u 2u 7t ?$" cpucase "1 2 3 5 7t" ":"
  check "CPU port 8 when the switch says so (hardware acceleration on)" "^vlan 1 ports 5u 3u 2u 8t ?$" cpucase "1 2 3 5 8t" ":"
  check "Switch left alone if the CPU port looks wrong" "^Not applied: could not tell" cpucase "1 2 3 5 8u" ":"
  check "Switch unreadable, acceleration on: port 8 (as the driver does)" "^vlan 1 ports 5u 3u 2u 8t ?$" \
    cpucase "" "nvram set ctf_fa_mode=2; nvram set gmac3_enable=0; nvram set vlan1ports='1 2 3 5 7*'"
  check "Switch unreadable, acceleration off: port 7 from vlan1ports" "^vlan 1 ports 5u 3u 2u 7t ?$" \
    cpucase "" "nvram set ctf_fa_mode=0; nvram set gmac3_enable=0; nvram set vlan1ports='1 2 3 5 7*'"
  rsh "rm -f /jffs/.emu-robocfg-show; nvram set ctf_fa_mode='$fa0'; nvram set gmac3_enable='$g0'; nvram set vlan1ports='$v0'; /usr/sbin/portiso start" >/dev/null 2>&1
  # LAN 1 shares switch port 5 with the 5 GHz module: never taken out of the LAN
  check "LAN 1 alone: refused, switch untouched (5 GHz module) (review)" "^Not applied: LAN 1 goes through the 5 GHz module" \
    cpucase "1 2 3 5 8t" "nvram set portiso_ports=1"
  check "LAN 1 and 4: only LAN 4 isolated, port 5 stays in the LAN (review)" "^vlan 1 ports 5u 3u 2u 8t ?$" \
    cpucase "1 2 3 5 8t" "nvram set portiso_ports='1 4'"
  rcheck "LAN 1 and 4: status says LAN 1 was left on the LAN (review)" "LAN 1 left on the LAN" "nvram get portiso_status"
  check "ISP WAN tag on the same VLAN: refused (review)" "^Not applied: VLAN 10 is the ISP's WAN tag" \
    cpucase "1 2 3 5 8t" "nvram set portiso_ports=4; nvram set switch_wantag=manual; nvram set switch_wan0tagid=10"
  rsh "rm -f /jffs/.emu-robocfg-show; nvram set portiso_ports=4; nvram set switch_wantag=none; nvram unset switch_wan0tagid; /usr/sbin/portiso start" >/dev/null 2>&1
  rcheck "Back to the router's own layout" "Active: LAN 4 isolated" "nvram get portiso_status"
  # switch it off again on the page
  web_login
  ns curl -s -m 10 -b /tmp/emu-cookies -H "Referer: http://$R/Advanced_PortIsolation_Content.asp" \
     --data "current_page=Advanced_PortIsolation_Content.asp&next_page=Advanced_PortIsolation_Content.asp&action_mode=apply&action_script=reboot&action_wait=5&portiso_enable=0&portiso_ports=4&portiso_router=0&portiso_lan=0" \
     http://$R/start_apply.htm -o /dev/null
  info "Port isolation switched off on the page, router restarting"; wait_reboot
  lan_dhcp
  rcheck "Off: no VLAN 10, no rules, switch untouched" "^none 0 0 ?$" \
    "echo \$(ls -d /sys/class/net/vlan10 2>/dev/null || echo none) \$(ebtables -L | grep -c vlan10) \$(grep -c 'vlan 10' /tmp/robocfg.log 2>/dev/null || echo 0)"
  rcheck "Off: status says so" "^Off ?$" "nvram get portiso_status"
  ;;
entware)
  # What amtm's Entware setup does: /opt -> <usb>/entware (via post-mount), official installer,
  # then opkg. Exercises USB storage, the post-mount hook, HTTPS downloads and /opt handling.
  rsh 'cat >> /jffs/scripts/post-mount <<"EOS"
[ -d "$1/entware" ] && ln -nsf "$1/entware" /tmp/opt
EOS
mkdir -p /tmp/mnt/ENTWARE/entware && ln -nsf /tmp/mnt/ENTWARE/entware /tmp/opt' >/dev/null 2>&1
  info "running Entware installer (armv7sf-k2.6) on the router"
  rsh 'cd /tmp && wget -q -O - https://bin.entware.net/armv7sf-k2.6/installer/generic.sh | sh' > "$W/entware-install.log" 2>&1
  check "Entware installer completed" "Congratulations|Entware is ready|installed" tail -5 "$W/entware-install.log"
  rcheck "opkg runs from USB (/opt)" "opkg version" "/opt/bin/opkg --version"
  rcheck "opkg update over HTTPS" "Updated list|Downloading" "/opt/bin/opkg update 2>&1 | tail -3"
  rcheck "opkg installs a package" "Configuring|installed" "/opt/bin/opkg install column 2>&1 | tail -2"
  rcheck "Entware binary runs" "^a +b" "printf 'a b\n' | /opt/bin/column -t"
  ;;
esac
echo "RESULT $NAME/$PHASE: $pass passed, $fail failed" | tee -a "$OUT"
