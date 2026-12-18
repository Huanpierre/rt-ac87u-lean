#!/usr/bin/env python3
"""Ignore settings left by stock 384.13_10 for features this build does not have.

Flashing over stock keeps NVRAM. An audit of the compiled rc/httpd code (each path checked)
found these leftovers still acting in lean:
  snmpd_enable+snmpd_wan  firewall accepts WAN UDP 161-162 (no SNMP daemon behind it)
  enable_webdav/webdav_aidisk  WAN TCP 443/8082 redirected to the router: breaks a DMZ host
                          (start_webdav() would set webdav_aidisk again from enable_webdav)
  apps_dl_share           Download Master: INPUT accept rules on every interface incl. WAN
  bwdpi_db_enable, tl_enable  hour_monitor tries the missing Trend Micro engine every hour
  qos_enable+qos_type=1   Adaptive QoS shown as on, does nothing (only both are reset: type 0
                          with QoS on would turn off hardware acceleration)
  preferred_lang!=EN      only EN.dict ships; every page re-read it
  misc_lpr_x              printer ports on WAN (only if set by hand)
adjust_lean_config() sets them at every boot, from config_format_compatibility_handler(),
before init-start, LAN, services and firewall start. It doesn't commit them itself, but the next
commit (any Apply in the web UI) saves the cleaned values, so after going back to stock those
features stay off until switched on again. Nothing is deleted.

Usage: 31-stale-settings.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")


def edit(path, old, new, what, marker=None):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    n = text.count(old)
    if marker and marker in text:   # later scripts (35) change the function, so look for its name
        print(f"  {what}: already applied"); return
    if new and new in text and n <= new.count(old):
        print(f"  {what}: already applied"); return
    if n != 1:
        sys.exit(f"ERROR {what}: expected 1 match in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


FUNC = r'''/* lean: settings left by stock for features this build does not have (31-stale-settings.py).
 * Set at every boot without a commit of their own; the next commit (any Apply) saves them. */
void adjust_lean_config(void)
{
#ifndef RTCONFIG_SNMPD
	nvram_set("snmpd_wan", "0");		/* WAN UDP 161-162 */
#endif
#ifndef RTCONFIG_WEBDAV
	nvram_set("enable_webdav", "0");	/* AiCloud: WAN 443/8082 redirected, breaks DMZ */
	nvram_set("webdav_aidisk", "0");
	nvram_set("webdav_proxy", "0");
#endif
#if !defined(RTCONFIG_APP_PREINSTALLED) && !defined(RTCONFIG_APP_NETINSTALLED)
	nvram_set("apps_dl_share", "0");	/* Download Master ports on WAN */
#endif
#ifndef RTCONFIG_BWDPI
	nvram_set("bwdpi_db_enable", "0");	/* hourly attempt to run the Trend Micro engine */
	if (nvram_get_int("qos_type") == 1) {	/* Adaptive QoS: both, see the script */
		nvram_set("qos_enable", "0");
		nvram_set("qos_type", "0");
	}
#endif
#ifndef RTCONFIG_TRAFFIC_LIMITER
	nvram_set("tl_enable", "0");
#endif
#ifndef RTCONFIG_USB_PRINTER
	nvram_set("misc_lpr_x", "0");		/* printer ports on WAN */
#endif
	if (!nvram_match("preferred_lang", "EN"))	/* only EN.dict in this build */
		nvram_set("preferred_lang", "EN");
}

void adjust_merlin_config(void)
'''

edit("rc/format.c", "void adjust_merlin_config(void)\n", FUNC, "adjust_lean_config()",
     marker="\nvoid adjust_lean_config(void)\n")
edit("rc/rc.h", "extern void adjust_merlin_config();\n",
     "extern void adjust_merlin_config();\nextern void adjust_lean_config(void);\n", "rc.h prototype")
edit("rc/init.c", "\tadjust_merlin_config();\n\tadjust_url_urlelist();\n",
     "\tadjust_merlin_config();\n\tadjust_lean_config();\n\tadjust_url_urlelist();\n", "call at boot")

subprocess.run(["git", "-C", LEAN, "add"] + [f"release/src/router/rc/{f}" for f in
               ("format.c", "rc.h", "init.c")], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: ignore stock settings of removed features "
                    "(SNMP/AiCloud/Download Master WAN rules, Adaptive QoS, Traffic Analyzer, language)"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                     text=True).stdout.strip())
