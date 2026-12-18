#!/bin/bash
# Static checks of an unpacked firmware root filesystem (e.g. /build/emu/<name>/rootfs).
# Usage: 55-rootfs-check.sh <rootfs-dir> [trx]
set -u
RF=${1%/}; TRX=${2:-}
pass=0; fail=0
ok()   { echo "PASS  $*"; pass=$((pass+1)); }
bad()  { echo "FAIL  $*"; fail=$((fail+1)); }
info() { echo "INFO  $*"; }

# 1. Every ELF's NEEDED libraries resolve inside the image
mapfile -t elfs < <(find "$RF" -type f -exec sh -c 'head -c4 "$1" | grep -q "ELF" && echo "$1"' _ {} \; 2>/dev/null)
missing=""; old_ssl=""
for f in "${elfs[@]}"; do
  rel=${f#$RF}
  dyn=$(readelf -d "$f" 2>/dev/null)
  rpath=$(echo "$dyn" | awk '/RPATH|RUNPATH/{gsub(/[\[\]]/,"",$5); print $5}' | tr ':' ' ')
  for lib in $(echo "$dyn" | awk '/NEEDED/{gsub(/[\[\]]/,"",$5); print $5}'); do
    found=""
    for d in /lib /usr/lib $rpath; do
      [ -e "$RF$d/$lib" ] && { found=1; break; }
    done
    [ -n "$found" ] || missing="$missing $rel->$lib"
    case $lib in libssl.so.1.0*|libcrypto.so.1.0*) old_ssl="$old_ssl $rel";; esac
  done
done
info "ELF files: ${#elfs[@]}"
echo "$missing" | tr ' ' '\n' | sed '/^$/d' | sort > "${RF%/rootfs}/unresolved-libs.txt"
[ -z "$missing" ] && ok "All shared-library dependencies resolve" || info "Unresolved libraries:$missing"
[ -z "$old_ssl" ] && ok "Nothing links OpenSSL 1.0.x" || info "Links OpenSSL 1.0.x:$(echo "$old_ssl" | tr ' ' '\n' | sort -u | tr '\n' ' ')"
ls "$RF"/usr/lib/libssl.so.1.0* "$RF"/usr/lib/libcrypto.so.1.0* >/dev/null 2>&1 &&
  info "OpenSSL 1.0.x libraries present" || info "OpenSSL 1.0.x libraries absent"

# 2. Components Diversion/amtm and the router itself need
need="sbin/rc usr/sbin/httpd usr/sbin/dnsmasq usr/sbin/curl usr/sbin/openssl usr/sbin/wget bin/busybox
      usr/bin/dropbearmulti usr/sbin/miniupnpd usr/sbin/avahi-daemon usr/sbin/iptables usr/sbin/ip
      sbin/udhcpc usr/sbin/crond usr/sbin/cru usr/sbin/nvram etc/ssl/certs/ca-certificates.crt
      usr/sbin/usb_modeswitch usr/sbin/comgt"
for p in $need; do
  if [ -e "$RF/$p" ] || [ -L "$RF/$p" ]; then ok "present: /$p"; else
    alt=$(find "$RF" -name "$(basename "$p")" \( -type f -o -type l \) 2>/dev/null | head -1)
    [ -n "$alt" ] && ok "present: ${alt#$RF}" || bad "missing: /$p"; fi
done
[ -f "$RF/etc/ssl/certs/ca-certificates.crt" ] || [ -f "$RF/rom/etc/ssl/certs/ca-certificates.crt" ] &&
  info "CA bundle: $(grep -c 'BEGIN CERTIFICATE' "$RF"/rom/etc/ssl/certs/ca-certificates.crt 2>/dev/null) certificates"

# 2b. Fixes from the reviews (29-review-fixes.py; stock fails some of these)
d=$RF/usr/bin/dropbearmulti
if readelf -h "$d" | grep -q 'DYN' && readelf -l "$d" | grep -q GNU_RELRO && readelf -d "$d" | grep -qE 'BIND_NOW|FLAGS.*NOW'
  then ok "dropbear hardened (PIE, RELRO, BIND_NOW)"; else bad "dropbear not hardened (PIE, RELRO, BIND_NOW)"; fi
readelf --dyn-syms "$d" | grep -q __stack_chk_fail && ok "dropbear has the stack protector" || bad "dropbear without the stack protector"
grep -qa 'curllst\|wglst' "$RF/usr/sbin/curl" "$RF/usr/sbin/wget" && bad "curl/wget contain ASUS call logging" || ok "curl/wget without ASUS call logging"
[ -e "$RF/bin/wps_monitor" ] && ok "present: /bin/wps_monitor" || bad "missing: /bin/wps_monitor"
# ASUS Router app discovery: lean's own infosvr (45-discovery.py), which imports nothing that could
# run a command or change a setting (ASUS's answered a manufacturing request with nvram_set)
f="$RF/usr/sbin/infosvr"
if [ -e "$f" ]; then
  imp=$(readelf --dyn-syms "$f" | awk '$7=="UND" {print $8}' | sed 's/@.*//' | grep -x -E \
    'system|popen|execl|execle|execlp|execv|execve|execvp|fork|vfork|nvram_set|nvram_unset|nvram_commit|_eval|eval|doSystem|f_write|f_write_string' | tr '\n' ' ')
  [ -z "$imp" ] && ok "infosvr (app discovery) can't run commands or change settings" || bad "infosvr imports: $imp"
else bad "missing: /usr/sbin/infosvr (ASUS Router app discovery)"; fi
grep -qa '38696,8,2,683D2D0ACB8C9B712A1948B27F741219298D0A450D612C483AF444A4C0FB2B16' "$RF/sbin/rc" &&
  ok "DNSSEC root key KSK-2024 known to rc" || bad "DNSSEC root key KSK-2024 not in rc"

# 3. Removed features (informational for the stock image, must be absent in lean)
gone="smbd nmbd vsftpd minidlna mt-daapd forked-daapd lighttpd tor snmpd pptpd openvpn aaews mastiff
      nt_center nt_monitor Notify_Event2NC u2ec lpd ntfs-3g asuswebstorage webdav_client
      dropbox_client ftpclient sambaclient usbclient wred dcd stubby libletsencrypt.so libasusnatnl.so
      tdts.ko ufsd.ko jnl.ko hfsplus.ko hfs.ko"
present=""
for g in $gone; do f=$(find "$RF" -name "$g" 2>/dev/null | head -1); [ -n "$f" ] && present="$present ${f#$RF}"; done
info "Removed-feature files present:${present:- none}"
echo "$present" > /tmp/rootfs-check-present.txt

# 3b. QoS removed (35-remove-qos.py; stock fails these)
n=$(strings "$RF/sbin/rc" | grep -c -e 'qos-start' -e '/tmp/qos' -e faketc -e BWLIT -e QOSO)
[ "$n" = 0 ] && ok "rc without QoS code" || bad "rc still has QoS code ($n strings)"
n=$(strings "$RF/usr/sbin/httpd" | grep -c -x -e qrate -e get_tcclass_array)
[ "$n" = 0 ] && ok "httpd without the QoS statistics handlers" || bad "httpd still has QoS handlers ($n)"
qp=""; for f in QoS_EZQoS.asp QoS_Stats.asp Advanced_QOSUserPrio_Content.asp Advanced_QOSUserRules_Content.asp \
  AdaptiveQoS_ROG.asp ajax_qos_default.xml ajax_gettcdata.asp rog.css images/ROG_Logo.png \
  images/New_ui/QoS.png images/New_ui/Bandwidth_Limiter.png images/New_ui/GameBoost_QoS.png \
  TrafficAnalyzer_Statistic.asp images/New_ui/TrafficAnalyzer.gif chart.js datepicker.css api.asp; do
  [ -e "$RF/www/$f" ] && qp="$qp $f"; done
[ -z "$qp" ] && ok "QoS, Traffic Analyzer and ROG app API pages removed" || bad "pages still present:$qp"
M="$RF/www/require/modules/menuTree.js"
grep -q 'url: "QoS_\|url: "Advanced_QOS\|url: "AdaptiveQoS' "$M" && bad "menu still lists QoS pages" || ok "menu without QoS pages"
grep -q 'Main_TrafficMonitor_realtime.asp' "$M" && ok "menu keeps Traffic Monitor" || bad "Traffic Monitor missing from the menu"
grep -q 'Advanced_PortIsolation_Content.asp' "$M" && ok "menu has LAN > Port Isolation" || bad "Port Isolation missing from the menu"
[ -x "$RF/usr/sbin/portiso" ] && [ -f "$RF/www/Advanced_PortIsolation_Content.asp" ] &&
  ok "Port Isolation script and page installed" || bad "Port Isolation script or page missing"

# 3c. Dark theme (37-theme.py): the stylesheet, and every page with a <head> linking it
if [ -s "$RF/www/lean_theme.css" ]; then
  # (the setup wizard, qis/ and QIS_wizard*, keeps the stock look on purpose)
  nolink=$(grep -rlis '</head' --include='*.asp' --include='*.htm' --include='*.html' "$RF/www" | xargs -r grep -L 'lean_theme.css' |
    sed "s|$RF/www/||" | grep -v -e '^qis/' -e '^qis_m/' -e '^QIS_wizard' -e '^MobileQIS_Login' | head -5)
  [ -z "$nolink" ] && ok "dark theme linked from every page but the setup wizard" || bad "pages without the theme: $nolink"
  qislink=$(grep -l 'lean_theme.css' "$RF"/www/QIS_wizard*.htm "$RF"/www/qis/*.htm 2>/dev/null | head -3)
  [ -z "$qislink" ] && ok "setup wizard left in the stock look" || bad "setup wizard pages half-themed: $qislink"
  [ "$(grep -o '{' "$RF/www/lean_theme.css" | wc -l)" = "$(grep -o '}' "$RF/www/lean_theme.css" | wc -l)" ] &&
    ok "theme stylesheet braces balanced" || bad "theme stylesheet has unbalanced braces"
  grep -q 'modern dark theme' "$RF/www/lean_theme.css" && ok "theme stylesheet is the dark one" || bad "theme stylesheet is not the dark version"
  [ "$(cat "$RF/www/tm.svg" "$RF/www/fan.svg" | grep -c 'lean theme: modern dark')" = 2 ] &&
  [ "$(cat "$RF/www/tm.svg" "$RF/www/fan.svg" | grep -c 'lean light theme')" = 0 ] &&
    ok "live graphs (Traffic Monitor, temperatures) themed dark" || bad "a live graph SVG is not themed, or keeps the old light block"
else
  bad "theme stylesheet missing"
fi

# 3d. Web UI leftovers of removed features (38-ui-leftovers.py)
strings "$RF/sbin/rc" | grep -qx 'noaidisk' && strings "$RF/sbin/rc" | grep -qx 'nomedia' &&
  ok "rc tells the web UI there's no AiDisk / media server" || bad "rc doesn't set noaidisk/nomedia"
grep -q 'retArray.push("Advanced_OpenVPNClient_Content.asp")' "$M" &&
  ok "VPN menu: no OpenVPN client page without OpenVPN" || bad "VPN menu still offers the OpenVPN client page"

# 3e. Second review (39-second-review.py, portiso/)
RE=/opt/brcm-arm/bin/arm-brcm-linux-uclibcgnueabi-readelf
weak=""
for b in usr/sbin/httpd usr/sbin/dnsmasq usr/sbin/miniupnpd usr/sbin/tftpd; do
  $RE -d "$RF/$b" 2>/dev/null | grep -q BIND_NOW && $RE -l "$RF/$b" 2>/dev/null | grep -q GNU_RELRO &&
    $RE --dyn-syms "$RF/$b" 2>/dev/null | grep -q __stack_chk_fail || weak="$weak ${b##*/}"
done
[ -z "$weak" ] && ok "LAN-facing daemons built hardened (stack protector, full RELRO): httpd dnsmasq miniupnpd tftpd" ||
  bad "not hardened:$weak"
gone=""
for p in Advanced_AiDisk_samba.asp aidisk.asp PrinterServer.asp mediaserver.asp Advanced_VPN_OpenVPN.asp \
         Advanced_OpenVPNClient_Content.asp Captive_Portal_Advanced_template.js.new aidisk/Aidisk-1.asp; do
  [ -e "$RF/www/$p" ] && gone="$gone $p"
done
[ -z "$gone" ] && ok "pages of removed features gone" || bad "still in www:$gone"
strings "$RF/usr/sbin/tftpd" | grep -q 'refused read of' && ok "TFTP server limits reads (saved configuration, logs)" ||
  bad "tftpd without the read limits"
grep -q 'LAN 1 goes through the 5 GHz module' "$RF/usr/sbin/portiso" && ! grep -q 'id="piso_lan1"' "$RF/www/Advanced_PortIsolation_Content.asp" &&
  ok "Port Isolation never takes LAN 1 (wired through the 5 GHz module)" || bad "Port Isolation still offers LAN 1"

# 3f. ASUS code review (40-asus-code-review.py)
H="$RF/usr/sbin/httpd"
strings "$H" | grep -q 'SameSite=Strict' && ! strings "$H" | grep -q '^enable_remote_control.cgi$' &&
  ok "web server: login cookie SameSite=Strict, no enable_remote_control.cgi (cross-site request forgery)" ||
  bad "web server still open to cross-site requests"
! strings "$H" | grep -qx 'set_variables' && ok "web server: ROG set_variables gone" || bad "set_variables still registered"
left=""; for b in usr/sbin/lld2d usr/sbin/wsdd2; do [ -e "$RF/$b" ] && left="$left ${b##*/}"; done
[ -z "$left" ] && ok "unused discovery daemons not shipped (lld2d, wsdd2)" || bad "still shipped:$left"
strings "$RF/usr/sbin/tftpd" | grep -q 'fb_data' && ok "TFTP server never serves the Feedback archive" || bad "tftpd without the fb_data rule"
strings "$RF/sbin/rc" | grep -qx 'enable_telnet_srv 0' && ok "rc switches the 5 GHz module's passwordless telnet off (CVE-2025-3461)" ||
  bad "rc never switches the module's telnet off"

# 3g. Web page fixes (42-page-fixes.py; stock fails these). Pages are templates here, as httpd reads them
W="$RF/www"
grep -q 'wl_channel_list_5g = \[<% channel_list_5g(); %>\]\[0\] || \[\];' "$W/Advanced_Wireless_Content.asp" &&
  ! grep -rqE '=\s*<%\s*channel_list_[0-9a-z_]+\(\);\s*%>\s*;' "$W" &&
  ok "Wireless page: an empty channel list (5 GHz module starting) can't stop the page and its menu" ||
  bad "Wireless page still breaks on an empty channel list"
n=$(grep -cE "JSON\.parse\('<%[^%]*%>'\)" "$W/chanspec.js"); m=$(grep -c "' || '\[\]')" "$W/chanspec.js")
[ "$n" = 0 ] && [ "$m" -ge 13 ] && grep -q 'wl_channel_list_5g = \[cur\];' "$W/chanspec.js" &&
  ok "chanspec.js: all $m channel lists may be empty; the saved 5 GHz channel is kept meanwhile" ||
  bad "chanspec.js: $n JSON lists without a fallback, $m with"
! grep -q 'jsonp' "$W/js/httpApi.js" && grep -q '"https://www.asus.com/support/FAQ/" + _faqNum' "$W/js/httpApi.js" &&
  ok "FAQ links: no script from www.asus.com runs in the admin page" || bad "httpApi.faqURL still loads JSONP from asus.com"
kept=$(cd "$W/aidisk" 2>/dev/null && ls | tr '\n' ' ')
[ "$kept" = "create_sharedfolder.asp delete_sharedfolder.asp modify_sharedfolder.asp popCreateFolder.asp popDeleteFolder.asp popModifyFolder.asp " ] &&
  ok "folder pop-ups of Tools > Other Settings shipped, nothing else of AiDisk" || bad "www/aidisk holds: ${kept:-nothing}"
left=""; for p in Advanced_Notification_Content.asp Advanced_MultiSubnet_Content.asp ajax_dms_status.asp; do [ -e "$W/$p" ] && left="$left $p"; done
[ -z "$left" ] && ok "dead hidden pages gone (Notification, multiple subnets, media server status)" || bad "still in www:$left"

# 4. Versions, by running the image's own binaries under ARM user-mode emulation
run() { local a0=$1 bin=$2; shift 2; qemu-arm-static -L "$RF" -0 "$a0" "$RF/$bin" "$@" 2>&1 | head -1; }
info "OpenSSL   $(run openssl usr/sbin/openssl version)"
info "curl      $(run curl usr/sbin/curl -V | cut -d' ' -f1-2,4-)"
info "dnsmasq   $(run dnsmasq usr/sbin/dnsmasq -v | cut -d' ' -f1-3)"
info "Dropbear  $(run dropbear usr/bin/dropbearmulti -V)"
info "BusyBox   $(run busybox bin/busybox | cut -d' ' -f1-2)"
info "zlib      $(strings "$RF"/usr/lib/libz.so.1 | grep -m1 -oE 'inflate [0-9.]+')"
info "miniupnpd $(strings "$RF"/usr/sbin/miniupnpd | grep -m1 -oE "MiniUPnPd/[0-9.]+")"
info "wget      $(run wget usr/sbin/wget --version | cut -d' ' -f1-3)"

# 5. Size
info "Unpacked size: $(du -sh --apparent-size "$RF" | cut -f1); www: $(du -sh --apparent-size "$RF/www" | cut -f1); dictionaries: $(ls "$RF"/www/*.dict 2>/dev/null | xargs -r -n1 basename | tr '\n' ' ')"
if [ -n "$TRX" ]; then
  size=$(stat -c %s "$TRX"); hdr=$(od -An -tu4 -j4 -N4 "$TRX" | tr -d ' ')
  info "TRX: $size bytes, header length $hdr"
  [ "$(head -c4 "$TRX")" = "HDR0" ] && [ "$size" = "$hdr" ] && ok "TRX header magic and length" || bad "TRX header"
fi
echo "RESULT rootfs-check: $pass passed, $fail failed"
