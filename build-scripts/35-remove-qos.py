#!/usr/bin/env python3
"""Remove QoS from the lean RT-AC87U build: traditional QoS, the bandwidth limiter (including the
guest-network limiter, which is the bandwidth limiter with per-SSID rules) and their pages.
Traffic Monitor (rstats: real-time, 24 h, daily/monthly, per device) and Parental Controls stay.

What goes:
  rc     qos.o is no longer linked (its bandwidth limiter had CVE-2023-39780). Every caller in
         the linked objects is removed, and the prototypes too, so a caller that was missed
         fails the link instead of slipping through.
         CTF/FA/LFP (hardware NAT) are no longer turned off by qos_enable, qos_type or stale
         guest limiter flags (init_switch / fa_mode_adjust run at boot BEFORE
         adjust_lean_config, so forcing qos_enable=0 alone would not be enough).
         restart_qos is kept as a no-op: the old handler flushed the whole iptables/ip6tables
         mangle table and the ebtables nat table without rebuilding them (TTL, DNSFilter6 and
         CTF-bypass marks were gone until the next firewall restart).
         adjust_lean_config() sets qos_enable=0 for every boot (not committed, like the others).
  httpd  "qos" in the ROG app API (set_variables, api.asp): it set qos_enable=1 + reboot and
         strcat'ed unchecked request values into a 4 KB stack buffer.
         qrate (tc class statistics) and get_tcclass_array (QoS_Stats.asp).
  www    QoS / bandwidth limiter / ROG First / QoS statistics pages, their images and the menu
         tabs; the guest network page no longer offers the limiter (it turned QoS on).
         Also Trend Micro's Traffic Analyzer leftovers (4 MB) and the ROG app API page (api.asp).

Usage: 35-remove-qos.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
TOUCHED = []


def _rw(path, fn):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    new = fn(text)
    if new is not None and new != text:
        open(p, "w", encoding="latin-1").write(new)
        if path not in TOUCHED:
            TOUCHED.append(path)


def edit(path, old, new, what):
    """Replace the single occurrence of old. Deletion: new == ""."""
    def fn(text):
        if new and old in new:                      # insertion, old stays in the file
            if new in text:
                print(f"  {what}: already applied"); return None
        elif text.count(old) == 0 and (not new or new in text):
            print(f"  {what}: already applied"); return None
        n = text.count(old)
        if n != 1:
            sys.exit(f"ERROR {what}: expected 1 match in {path}, found {n}")
        print(f"  {what}: applied")
        return text.replace(old, new)
    _rw(path, fn)


def cut(path, start, end, new, what, lines, must=()):
    """Replace from the single occurrence of start through the first end after it
    (at most `lines` lines, and it must contain every string in must)."""
    def fn(text):
        n = text.count(start)
        if n == 0:
            print(f"  {what}: already applied"); return None
        if n != 1:
            sys.exit(f"ERROR {what}: expected 1 start match in {path}, found {n}")
        i = text.index(start)
        j = text.find(end, i)
        if j < 0:
            sys.exit(f"ERROR {what}: end marker not found in {path}")
        region = text[i:j + len(end)]
        for m in must:
            if m not in region:
                sys.exit(f"ERROR {what}: region does not contain {m!r}")
        if region.count("\n") > lines:
            sys.exit(f"ERROR {what}: region is {region.count(chr(10))} lines, expected at most {lines}")
        print(f"  {what}: applied ({region.count(chr(10))} lines)")
        return text[:i] + new + text[j + len(end):]
    _rw(path, fn)


def drop_line(path, prefix, what):
    def fn(text):
        found = re.findall(r"^" + re.escape(prefix) + r"[^\n]*\n", text, re.M)
        if not found:
            print(f"  {what}: already applied"); return None
        if len(found) != 1:
            sys.exit(f"ERROR {what}: expected 1 line in {path}, found {len(found)}")
        print(f"  {what}: applied")
        return text.replace(found[0], "")
    _rw(path, fn)


print("rc")
edit("rc/Makefile",
     "OBJS += watchdog.o $(if $(RTCONFIG_MULTIWAN_CFG),qos_multiwan.o,qos.o) udhcpc.o ate.o\n",
     "# lean: QoS removed (35-remove-qos.py), qos.o / qos_multiwan.o not built\n"
     "OBJS += watchdog.o udhcpc.o ate.o\n", "rc/Makefile: no qos.o")

edit("rc/rc.h",
     "/* qos.c */\n"
     "extern void set_codel_patch(void);\n"
     "extern void remove_codel_patch(void);\n"
     "extern int start_iQos(void);\n"
     "extern void stop_iQos(void);\n"
     "extern void del_iQosRules(void);\n"
     "extern int add_iQosRules(char *pcWANIF);\n"
     "#ifdef CONFIG_BCMWL5\n"
     "extern void del_EbtablesRules(void);\n"
     "extern void add_EbtablesRules(void);\n"
     "#endif\n"
     "extern void ForceDisableWLan_bw(void);\n"
     "extern int check_wl_guest_bw_enable();\n"
     "\n", "", "rc.h: qos.c prototypes")

# wan_down(): tc rules no longer exist
edit("rc/wan.c", "\t\tstop_iQos(); // clean all tc rules\n", "", "wan.c: wan_down stop_iQos")
# wan_up(), non-BWDPI branch
edit("rc/wan.c", "#else\n\tstart_iQos();\n#endif\n", "#endif\n", "wan.c: wan_up start_iQos")

# "rc qos on|off" test command
cut("rc/rc.c",
    "\t\telse if (strcmp(argv[1], \"qos\") == 0) {//qos test\n",
    "\t\t\t\tstop_iQos();\n\t\t\t\tdel_iQosRules();\n\t\t\t}\n\t\t}\n",
    "", "rc.c: 'rc qos' test command", 80, must=("add_iQosRules", "start_iQos();"))

cut("rc/services.c",
    "static void QOS_CONTROL()\n{\n",
    "#endif\n}\n\nvoid check_services(void)\n",
    "void check_services(void)\n", "services.c: QOS_CONTROL()", 26,
    must=("add_iQosRules(", "start_iQos();"))
cut("rc/services.c",
    "\telse if (strcmp(script, \"qos\") == 0)\n\t{\n\t\tnvram_set(\"restart_qo\", \"1\");\n",
    "\t\t\tQOS_CONTROL();\n\t\t}\n\t\tnvram_set(\"restart_qo\", \"0\");\n\t}\n",
    "\telse if (strcmp(script, \"qos\") == 0)\n"
    "\t{\n"
    "\t\t/* lean: QoS removed (35-remove-qos.py). Kept as a no-op so pages and apps that still\n"
    "\t\t * ask for restart_qos are not logged as unrecognized; the old handler also flushed\n"
    "\t\t * the whole mangle and ebtables nat tables without rebuilding them. */\n"
    "\t}\n", "services.c: restart_qos handler", 31, must=("stop_iQos();", "del_iQosRules();", "ForceDisableWLan_bw();"))

edit("rc/lan.c",
     "#ifdef CONFIG_BCMWL5\n\t/* for MultiSSID */\n\tif(nvram_get_int(\"qos_enable\") == 1) {\n"
     "\t\tdel_EbtablesRules(); // flush ebtables nat table\n\t\tadd_EbtablesRules();\n\t}\n#endif\n\n",
     "", "lan.c: guest QoS ebtables marks")

FLUSH = ("\t/* lean: QoS removed, start from an empty mangle table */\n"
         "\teval(\"iptables\", \"-t\", \"mangle\", \"-F\");\n"
         "#ifdef RTCONFIG_IPV6\n"
         "\teval(\"ip6tables\", \"-t\", \"mangle\", \"-F\");\n"
         "#endif\n\n")
QOSO = ("#ifdef RTCONFIG_IPV6\n"
        "\tif (ipv6_enabled() && nvram_get_int(\"qos_enable\") == 1 && !nvram_get_int(\"qos_type\")) {\n"
        "\t\t/* Create QOSOx chain for TQoS */\n"
        "\t\tfor (unit = WAN_UNIT_FIRST; unit < WAN_UNIT_MAX; ++unit) {\n"
        "\t\t\tsnprintf(chain, sizeof(chain), \"QOSO%d\", unit);\n"
        "\t\t\teval(\"ip6tables\", \"-t\", \"mangle\", \"-N\", chain);\n"
        "\t\t}\n"
        "\t}\n"
        "#endif\n\n")
ELSE_FLUSH = ("\telse {\n"
              "\t\teval(\"iptables\", \"-t\", \"mangle\", \"-F\");\n"
              "#ifdef RTCONFIG_IPV6\n"
              "\t\teval(\"ip6tables\", \"-t\", \"mangle\", \"-F\");\n"
              "#endif\n"
              "\t}\n\n")
# mangle_setting()
edit("rc/firewall.c",
     "mangle_setting(char *wan_if, char *wan_ip, char *lan_if, char *lan_ip, char *logaccept, char *logdrop)\n{\n"
     "#ifdef RTCONFIG_IPV6\n\tint unit;\n\tchar chain[sizeof(\"QOSOxXXX\")];\n#endif\n",
     "mangle_setting(char *wan_if, char *wan_ip, char *lan_if, char *lan_ip, char *logaccept, char *logdrop)\n{\n",
     "firewall.c: mangle_setting QOSO variables")
edit("rc/firewall.c",
     "\tif(nvram_get_int(\"qos_enable\") == 1 && nvram_get_int(\"qos_type\") != 1){\n"
     "\t\t\tadd_iQosRules(wan_if);\n\t}\n" + ELSE_FLUSH + QOSO,
     FLUSH, "firewall.c: mangle_setting QoS rules")
# mangle_setting2() (DUALWAN / MULTICAST_IPTV, the one RT-AC87U uses)
edit("rc/firewall.c",
     "\tchar *wan_if;\n\tchar chain[sizeof(\"QOSOxXXX\")];\n\tint wan_max_unit = WAN_UNIT_MAX;\n",
     "\tchar *wan_if;\n\tint wan_max_unit = WAN_UNIT_MAX;\n", "firewall.c: mangle_setting2 QOSO variable")
edit("rc/firewall.c",
     "\tif(nvram_get_int(\"qos_enable\") == 1 && nvram_get_int(\"qos_type\") != 1){\n"
     "\t\tfor(unit = WAN_UNIT_FIRST; unit < wan_max_unit; ++unit){\n"
     "\t\t\tif(!is_wan_connect(unit))\n\t\t\t\tcontinue;\n\n"
     "\t\t\twan_if = get_wan_ifname(unit);\n"
     "//#ifdef RTCONFIG_MULTICAST_IPTV\n"
     "\t\t\tif (nvram_get_int(\"switch_stb_x\") > 6 &&\n"
     "\t\t\t    strstr(nvram_safe_get(\"iptv_wan_ifnames\"), wan_if) != NULL)\n\t\t\t\tcontinue;\n"
     "//#endif\n"
     "\t\t\tadd_iQosRules(wan_if);\n\t\t}\n\t}\n" + ELSE_FLUSH,
     FLUSH, "firewall.c: mangle_setting2 QoS rules")
edit("rc/firewall.c", QOSO + "#ifdef RTCONFIG_FBWIFI\n", "#ifdef RTCONFIG_FBWIFI\n",
     "firewall.c: mangle_setting2 QOSO chains")

# boot: hardware NAT no longer turned off by QoS / guest limiter settings
edit("rc/sysdeps/init-broadcom.c",
     "\tif ((nvram_get_int(\"qos_enable\") == 1 && nvram_get_int(\"qos_type\") == 0) ||\n"
     "\t    (check_wl_guest_bw_enable()  || (nvram_get_int(\"qos_enable\") && nvram_get_int(\"qos_type\") == 2)) ||\n"
     "#if defined(RTCONFIG_AMAS) && defined(RTCONFIG_BCM_7114)\n",
     "\t/* lean: QoS and the bandwidth limiter are removed, they no longer turn CTF off */\n"
     "\tif (\n"
     "#if defined(RTCONFIG_AMAS) && defined(RTCONFIG_BCM_7114)\n",
     "init-broadcom.c: ctf_disable")
edit("rc/sysdeps/init-broadcom.c",
     "\tif (nvram_get_int(\"qos_enable\") == 1 || nvram_get_int(\"lfp_disable_force\")) {\n",
     "\tif (nvram_get_int(\"lfp_disable_force\")) {\t/* lean: QoS removed */\n",
     "init-broadcom.c: lfp_disable")
edit("rc/init.c",
     "\t\t\t&& !nvram_match(\"gmac3_enable\", \"1\")\n\t\t\t&& !nvram_get_int(\"qos_enable\")\n",
     "\t\t\t&& !nvram_match(\"gmac3_enable\", \"1\")\n", "init.c: fa_mode_adjust")

# pages and apps see QoS off (this boot only, like the rest of adjust_lean_config)
edit("rc/format.c",
     "\t\tnvram_set(\"qos_type\", \"0\");\n\t}\n#endif\n#ifndef RTCONFIG_TRAFFIC_LIMITER\n",
     "\t\tnvram_set(\"qos_type\", \"0\");\n\t}\n#endif\n"
     "\tnvram_set(\"qos_enable\", \"0\");\t\t/* QoS removed (35-remove-qos.py) */\n"
     "#ifndef RTCONFIG_TRAFFIC_LIMITER\n", "format.c: adjust_lean_config qos_enable=0")

print("httpd")
edit("httpd/web.c", "#define ApiMaxNumQos 32\n", "", "web.c: ApiMaxNumQos")
cut("httpd/web.c",
    "\telse if(!strcmp(apiName, \"qos\")){\n",
    "\t\telse{\n\t\t\t\tretStatus = 3;\n\t\t}\n\t}\n\telse{\n\t\tretStatus = 3;\n\t}\n",
    "\telse{\n\t\tretStatus = 3;\n\t}\n", "web.c: set_variables 'qos' API", 202,
    must=("qos_rulelist", "ApiMaxNumQos", "sys_reboot"))
cut("httpd/web.c",
    "// qos svg support 2010.08 Viz vvvvvvvvvvvv\nvoid asp_ctcount(",
    "\tret += websWrite(wp, \"];\");\n\treturn 0;\n}\n\n",
    "", "web.c: asp_ctcount + ej_qos_packet", 152, must=("int ej_qos_packet(",))
edit("httpd/web.c", "\t{ \"qrate\", ej_qos_packet},\n", "", "web.c: qrate")
edit("httpd/web.c", "\t{ \"get_tcclass_array\", ej_tcclass_dump_array},\n", "", "web.c: get_tcclass_array")
cut("httpd/data_arrays.c",
    "int ej_tcclass_dump_array(int eid, webs_t wp, int argc, char_t **argv) {\n",
    "\tret += websWrite(wp, \"[]];\\n\");\n\treturn ret;\n}\n\n",
    "", "data_arrays.c: tc class dump", 86, must=("int tcclass_dump(FILE *fp, webs_t wp) {",))
edit("httpd/data_arrays.h",
     "extern int ej_tcclass_dump_array(int eid, webs_t wp, int argc, char_t **argv);\n"
     "int tcclass_dump(FILE *fp, webs_t wp);\n", "", "data_arrays.h: prototypes")

print("www")
MENU = "www/require/menuTrees/menuTree_no_bwdpi.js"   # the menu RT-AC87U ships (www/Makefile)
for page in ("QoS_EZQoS.asp", "QoS_Stats.asp", "AdaptiveQoS_ROG.asp", "AdaptiveQoS_TrafficLimiter.asp",
             "Advanced_QOSUserPrio_Content.asp", "Advanced_QOSUserRules_Content.asp"):
    drop_line(MENU, f'\t\t\t\t\t{{url: "{page}",', f"menu: {page}")

edit("www/Guest_network.asp",
     "\tif(decodeURIComponent(gn_array[idx][18]) == 1)\n\t\tdocument.form.bw_enabled_x[0].checked = true;\n"
     "\telse\n\t\tdocument.form.bw_enabled_x[1].checked = true;\n",
     "\tdocument.form.bw_enabled_x[1].checked = true;\t/* lean: no bandwidth limiter (QoS removed) */\n",
     "Guest_network.asp: limiter off")
edit("www/Guest_network.asp", "\tshow_bandwidth(unit_bw_enabled);\n", "\tshow_bandwidth(0);\n",
     "Guest_network.asp: limiter settings hidden")
edit("www/Guest_network.asp", '<tr id="bw_limiter_field" class="captive_portal_control_class">',
     '<tr id="bw_limiter_field" style="display:none;">', "Guest_network.asp: limiter row hidden")
edit("www/Guest_network.asp", '<tr id="bw_limiter_settings">',
     '<tr id="bw_limiter_settings" style="display:none;">', "Guest_network.asp: rates row hidden")

TL = ("ifneq ($(RTCONFIG_TRAFFIC_LIMITER), y)\n"
      "\trm -rf $(INSTALLDIR)/www/AdaptiveQoS_TrafficLimiter.asp\n"
      "\trm -rf $(INSTALLDIR)/www/ajax/getTrafficLimiter.asp\n"
      "endif\n")
edit("www/Makefile", TL,
     TL + "# lean: QoS removed (35-remove-qos.py); the Traffic Monitor pages stay\n"
     + "".join(f"\trm -f $(INSTALLDIR)/www/{f}\n" for f in (
         "QoS_EZQoS.asp", "QoS_Stats.asp", "Advanced_QOSUserPrio_Content.asp",
         "Advanced_QOSUserRules_Content.asp", "AdaptiveQoS_ROG.asp", "ajax_qos_default.xml",
         "ajax_gettcdata.asp", "rog.css", "images/ROG_Logo.png", "images/New_ui/QoS.png",
         "images/New_ui/Bandwidth_Limiter.png", "images/New_ui/GameBoost_QoS.png")),
     "www/Makefile: QoS pages")

# Not QoS, but the same kind of leftover. Trend Micro's Traffic Analyzer page and its files (4 MB,
# 3.96 MB of it one animation) were only removed for models without the Traffic Analyzer, which
# the RT-AC87U has with Trend Micro; nothing else in the image uses them. api.asp is the ROG
# gaming app's API (set_variables): its remaining branches strcat request values into a 4 KB
# stack buffer, and nothing in this build links to it.
LAST = "\trm -f $(INSTALLDIR)/www/images/New_ui/GameBoost_QoS.png\n"
edit("www/Makefile", LAST,
     LAST + "# lean: Traffic Analyzer leftovers (no Trend Micro) and the ROG app API\n"
     + "".join(f"\trm -f $(INSTALLDIR)/www/{f}\n" for f in (
         "TrafficAnalyzer_Statistic.asp", "images/New_ui/TrafficAnalyzer.gif",
         "images/New_ui/cancel.svg", "chart.js", "datepicker.css", "api.asp")),
     "www/Makefile: Traffic Analyzer leftovers, api.asp")

# nothing that was removed may still be referenced where it is compiled or shipped
LEFT = [("rc/Makefile", ",qos.o)"),("rc/rc.h", "iQos"), ("rc/rc.c", "iQos"), ("rc/lan.c", "EbtablesRules"),
        ("rc/firewall.c", "iQosRules"), ("rc/firewall.c", "QOSO"), ("rc/services.c", "static void QOS_CONTROL"),
        ("rc/services.c", "ForceDisableWLan_bw"), ("rc/sysdeps/init-broadcom.c", "check_wl_guest_bw_enable"),
        ("rc/sysdeps/init-broadcom.c", "nvram_get_int(\"qos_enable\") == 1 ||"),
        ("rc/init.c", "!nvram_get_int(\"qos_enable\")"), ("httpd/web.c", "ej_qos_packet"),
        ("httpd/web.c", "tcclass"), ("httpd/web.c", "ApiMaxNumQos"), ("httpd/data_arrays.c", "tcclass"),
        (MENU, '{url: "QoS_'), (MENU, '{url: "Advanced_QOS'), (MENU, '{url: "AdaptiveQoS')]
bad = [f"{p}: {s}" for p, s in LEFT if s in open(os.path.join(R, p), encoding="latin-1").read()]
if bad:
    sys.exit("ERROR still referenced:\n  " + "\n  ".join(bad))
print("  no references left")

if subprocess.run(["git", "-C", LEAN, "rev-parse", "--git-dir"], capture_output=True).returncode == 0:
    subprocess.run(["git", "-C", LEAN, "add"] + [f"release/src/router/{f}" for f in (
        "rc/Makefile", "rc/rc.h", "rc/wan.c", "rc/rc.c", "rc/services.c", "rc/lan.c", "rc/firewall.c",
        "rc/sysdeps/init-broadcom.c", "rc/init.c", "rc/format.c", "httpd/web.c", "httpd/data_arrays.c",
        "httpd/data_arrays.h", MENU, "www/Guest_network.asp", "www/Makefile")], check=True)
    if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
        subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                        "commit", "-qm", "RT-AC87U lean: remove QoS (traditional QoS, bandwidth limiter, "
                        "guest limiter, ROG app QoS API, QoS pages); hardware NAT no longer turned off by it"],
                       check=True)
    print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                         text=True).stdout.strip())
else:
    print("  (not a git tree, nothing committed) changed:", " ".join(TOUCHED) or "none")
