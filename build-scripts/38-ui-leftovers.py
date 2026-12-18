#!/usr/bin/env python3
"""Web UI leftovers of removed features: USB Application and the VPN menu.

USB Application. The build has no Samba, FTP, media server or ASUS add-on installer, but rc never told the web UI,
so USB Application still offered AiDisk, Servers Center (Samba/FTP) and "Media Server: Install",
and the Network Map's disk panel offered the AiDisk wizard. rc now sets the UI's existing
"not built" flags (noaidisk, nomedia, nodm) from the build configuration, and the page also drops
Servers Center when there is no file sharing.

Also fixes the page picking out the 3G/4G entry by its position (4th): with the printer server
gone it is no longer 4th, so it lost its "switch the WAN unit first" handling and support link.
It is now picked out by its page.

VPN menu. Its "VPN Client" tab opened Merlin's OpenVPN client page, which can do nothing
without OpenVPN, while the PPTP/L2TP client page (which works, and already hides its OpenVPN
choice when OpenVPN isn't built) sat unreachable behind it. Without OpenVPN the tab now opens
the PPTP/L2TP client page.

Also sets the version to 384.13_10-lean3 (lean2 + light theme + these fixes).

Usage: 38-ui-leftovers.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")


def edit(path, old, new, what, count=1, marker=None):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    if (marker or new) in text:
        print(f"  {what}: already applied"); return
    n = text.count(old)
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


edit("rc/init.c", '\tadd_rc_support("am_addons");\n',
     '\tadd_rc_support("am_addons");\n'
     '\n'
     '#if !defined(RTCONFIG_SAMBASRV) && !defined(RTCONFIG_FTP)\n'
     '\tadd_rc_support("noaidisk");\t/* lean: no file sharing, so no AiDisk or Servers Center */\n'
     '#endif\n'
     '#ifndef RTCONFIG_MEDIA_SERVER\n'
     '\tadd_rc_support("nomedia");\t/* lean: no media server, built in or downloadable */\n'
     '#endif\n'
     '#if !defined(RTCONFIG_APP_PREINSTALLED) && !defined(RTCONFIG_APP_NETINSTALLED)\n'
     '\tadd_rc_support("nodm");\t\t/* lean: no ASUS add-on installer, so no Download Master */\n'
     '#endif\n',
     "rc_support: noaidisk/nomedia/nodm from the build", marker='add_rc_support("noaidisk");\t/* lean')

# (getIndexByValue2D returns -1 when nothing matches, and del(undefined) would then double the
# list, so the removal checks first)
AIDISK_DEL = ('noaidisk_support)\n\t\tdefault_apps_array = '
              'default_apps_array.del(default_apps_array.getIndexByValue2D("AiDisk")[0]);\n')
edit("www/APP_Installation.asp", AIDISK_DEL,
     AIDISK_DEL +
     '\tif(noaidisk_support && default_apps_array.getIndexByValue2D("<#Servers_Center#>") != -1)'
     '\t// lean: no file sharing, so no Servers Center either\n'
     '\t\tdefault_apps_array = default_apps_array.del(default_apps_array.getIndexByValue2D("<#Servers_Center#>")[0]);\n',
     "USB Application: Servers Center hidden without file sharing",
     marker="no file sharing, so no Servers Center")

edit("www/APP_Installation.asp", "if(i == 3 && wan_unit_orig != usb_index && usb_index != -1)",
     'if(default_apps_array[i][1] == "Advanced_Modem_Content.asp" && wan_unit_orig != usb_index && usb_index != -1)',
     "USB Application: 3G/4G found by page, not position (link)", count=2)
edit("www/APP_Installation.asp", "if(i ==3){",
     'if(default_apps_array[i][1] == "Advanced_Modem_Content.asp"){',
     "USB Application: 3G/4G found by page, not position (support link)")

MENU = "www/require/menuTrees/menuTree_no_bwdpi.js"   # the menu this model's build installs
edit(MENU, '\t\t\t\t\t{url: "Advanced_VPNClient_Content.asp", tabName: "__INHERIT__"},\n',
     '\t\t\t\t\t{url: "Advanced_VPNClient_Content.asp", tabName: (openvpnd_support) ? "__INHERIT__" : '
     '((vpn_fusion_support) ? "<#VPN_Fusion#>" : "<#vpnc_title#>")},\t/* lean: own tab without OpenVPN */\n',
     "VPN menu: PPTP/L2TP client gets the VPN Client tab without OpenVPN")
edit(MENU, '\t\t\t\tif(!openvpnd_support){\n\t\t\t\t\tretArray.push("Advanced_VPN_OpenVPN.asp");\n',
     '\t\t\t\tif(!openvpnd_support){\n\t\t\t\t\tretArray.push("Advanced_VPN_OpenVPN.asp");\n'
     '\t\t\t\t\tretArray.push("Advanced_OpenVPNClient_Content.asp");\t/* lean: nothing to configure without OpenVPN */\n',
     "VPN menu: OpenVPN client page hidden without OpenVPN")

# version: lean3 is lean2 plus the light theme (37) and these fixes, so the firmware page tells them apart
VER = "release/src-rt-6.x.4708/version.conf"
v = open(os.path.join(LEAN, VER)).read()
m = re.search(r"(?m)^EXTENDNO=10-lean(\d+)", v)
v2 = v if m and int(m.group(1)) >= 3 else re.sub(r"(?m)^EXTENDNO=.*$", "EXTENDNO=10-lean3", v)  # never lowers it
if v2 != v:
    open(os.path.join(LEAN, VER), "w").write(v2)
print("  version: 384.13_10-lean3")

subprocess.run(["git", "-C", LEAN, "add", "-f", "release/src/router/rc/init.c", VER,
                "release/src/router/www/APP_Installation.asp", "release/src/router/" + MENU], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: web UI leftovers of removed features (USB Application, VPN Client tab); version 384.13_10-lean3"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
