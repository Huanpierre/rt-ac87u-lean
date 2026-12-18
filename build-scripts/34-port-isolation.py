#!/usr/bin/env python3
"""LAN > Port Isolation: a web page and a small script (portiso/) that put chosen LAN ports in
their own switch VLAN, bridged into the LAN and filtered so their devices reach the internet only.
It replaces a hand-written firewall-start script (robocfg + vconfig + brctl + ebtables) and fixes
what that script could not:
  * rc re-applies it when the LAN comes up, right after a Wi-Fi restart (which flushes every
    ebtables rule) and before firewall-start, instead of only at firewall restarts;
  * UDP to the router is limited to DHCP and DNS (the script left TFTP with the 5 GHz password
    file, NAT-PMP port mapping, the 5 GHz module's control port etc. open);
  * DNS over TCP works (the script blocked all TCP to the LAN subnet, including port 53);
  * rules are never duplicated and never briefly missing while being replaced.

Usage: 34-port-isolation.py /build/merlin-lean      (idempotent)
"""
import os, re, shutil, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
HERE = os.path.dirname(os.path.abspath(__file__))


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


def copy(src, dst):
    s = os.path.join(HERE, "portiso", src)
    d = os.path.join(R, dst)
    data = open(s, "rb").read().replace(b"\r\n", b"\n")
    if os.path.exists(d) and open(d, "rb").read() == data:
        print(f"  {dst}: up to date"); return
    open(d, "wb").write(data)
    print(f"  {dst}: copied")


copy("portiso.sh", "rc/portiso.sh")
copy("Advanced_PortIsolation_Content.asp", "www/Advanced_PortIsolation_Content.asp")

edit("rc/Makefile", "\t@chmod 0500 $(INSTALLDIR)/sbin/rc\n",
     "\t@chmod 0500 $(INSTALLDIR)/sbin/rc\n\t@install -D -m 0755 portiso.sh $(INSTALLDIR)/usr/sbin/portiso\n",
     "install portiso")

edit("shared/defaults.c",
     '\t{ "jumbo_frame_enable", "0", CKN_STR1, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n',
     '\t{ "jumbo_frame_enable", "0", CKN_STR1, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t/* lean: LAN > Port Isolation (rc/portiso.sh) */\n'
     '\t{ "portiso_enable", "0", CKN_STR1, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t{ "portiso_ports", "", CKN_STR8, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t{ "portiso_router", "0", CKN_STR1, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t{ "portiso_lan", "0", CKN_STR1, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t{ "portiso_vid", "10", CKN_STR4, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n'
     '\t{ "portiso_parent", "", CKN_STR16, CKN_TYPE_DEFAULT, CKN_ACC_LEVEL_DEFAULT, CKN_ENC_DEFAULT, 0 },\n',
     "nvram defaults", marker='"portiso_enable"')

# rc hooks
edit("rc/lan.c", "\t//update_macfilter_relist();start lan??\n#endif\n",
     "\t//update_macfilter_relist();start lan??\n#endif\n"
     "\teval(\"/usr/sbin/portiso\", \"start\");\t/* lean: LAN port isolation */\n",
     "start_lan hook", marker='eval("/usr/sbin/portiso", "start");\t/* lean: LAN port isolation */\n#if defined(RTCONFIG_QCA_LBD)')
edit("rc/lan.c", "\tsetup_leds();   // Refresh LED state if in Stealth Mode\n",
     "\teval(\"/usr/sbin/portiso\", \"rules\");\t/* lean: after the guest rules, every rebuild */\n"
     "\tsetup_leds();   // Refresh LED state if in Stealth Mode\n",
     "lanaccess_wl hook", marker='eval("/usr/sbin/portiso", "rules");\t/* lean: after the guest rules')
edit("rc/lan.c",
     "\tif (module_loaded(\"ebtables\")) {\n\t\teval(\"ebtables\", \"-F\");\n\t\teval(\"ebtables\", \"-t\", \"broute\", \"-F\");\n\t}\n\n#ifdef HND_ROUTER\n",
     "\tif (module_loaded(\"ebtables\")) {\n\t\teval(\"ebtables\", \"-F\");\n\t\teval(\"ebtables\", \"-t\", \"broute\", \"-F\");\n"
     "\t\teval(\"/usr/sbin/portiso\", \"rules\");\t/* lean: no gap while Wi-Fi restarts */\n\t}\n\n#ifdef HND_ROUTER\n",
     "stop_lan_wl hook", marker="no gap while Wi-Fi restarts")
edit("rc/firewall.c", "\trun_custom_script(\"firewall-start\", 0, wan_if, NULL);\n",
     "\teval(\"/usr/sbin/portiso\", \"start\");\t/* lean: LAN port isolation, before user scripts */\n"
     "\trun_custom_script(\"firewall-start\", 0, wan_if, NULL);\n",
     "firewall hook", marker="LAN port isolation, before user scripts")

# menu: LAN tab, hidden outside router mode like IPTV and Switch Control. Without Trend Micro
# (RTCONFIG_BWDPI) www/Makefile installs menuTrees/menuTree_no_bwdpi.js as modules/menuTree.js,
# so that is the menu this build ships; both get the tab.
MENUS = ("www/require/menuTrees/menuTree_no_bwdpi.js", "www/require/modules/menuTree.js")
for m in MENUS:
    edit(m,
         '{url: "Advanced_SwitchCtrl_Content.asp", tabName: "<#Switch_itemname#>"},\n',
         '{url: "Advanced_SwitchCtrl_Content.asp", tabName: "<#Switch_itemname#>"},\n'
         '\t\t\t\t\t{url: "Advanced_PortIsolation_Content.asp", tabName: "Port Isolation"},\n',
         f"menu tab ({os.path.basename(m)})", marker='{url: "Advanced_PortIsolation_Content.asp"')
    p = os.path.join(R, m)
    t = open(p, encoding="utf-8").read()
    if 'retArray.push("Advanced_PortIsolation_Content.asp")' in t:
        print(f"  menu hidden outside router mode ({os.path.basename(m)}): already applied")
        continue
    t, n = re.subn(r'(\n(\s*)retArray\.push\("Advanced_IPTV_Content\.asp"\);\n\s*retArray\.push\("Advanced_SwitchCtrl_Content\.asp"\);)',
                   r'\1\n\2retArray.push("Advanced_PortIsolation_Content.asp");', t)
    if n != 3:
        sys.exit(f"ERROR menu hide ({m}): expected 3 mode blocks, found {n}")
    open(p, "w", encoding="utf-8").write(t)
    print(f"  menu hidden outside router mode ({os.path.basename(m)}): applied")

subprocess.run(["git", "-C", LEAN, "add", "-f"] + [f"release/src/router/{f}" for f in (
    "rc/portiso.sh", "www/Advanced_PortIsolation_Content.asp", "rc/Makefile", "shared/defaults.c",
    "rc/lan.c", "rc/firewall.c") + MENUS], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: LAN > Port Isolation (web page + rc/portiso.sh)"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
