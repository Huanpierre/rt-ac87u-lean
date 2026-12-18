#!/usr/bin/env python3
"""Fixes from loading every web page in the emulator and recording script errors, missing files
and whether the side menu was drawn (stock and lean side by side, December 2026).

1. Wireless > General lost its side menu and did nothing whenever the 5 GHz (Quantenna) module
   wasn't answering: the first minute or two after every boot, or if the module failed to start.
   ASUS's httpd then writes nothing for the channel list, and this model's copy of the page
   (sysdep/RT-AC66U, shared with the RT-AC87U) puts that straight into a script line,
   "wl_channel_list_5g = ;", a syntax error that stops the page's whole script. The page now
   takes an empty answer as "no list yet", as the generic page already does; chanspec.js does the
   same for its JSON lists. Stock has the same fault.
2. FAQ links (18 pages): httpApi.faqURL loaded a JSONP script from www.asus.com into the admin
   page, only to check whether a translated FAQ existed (and the language lookup produced
   "https://www.asus.comundefined/..."). Code from the internet doesn't run in the router's admin
   page any more; the link goes straight to the English FAQ (the only language shipped).
3. 39-second-review.py removed all of www/aidisk, but Tools > Other Settings' folder picker (for
   the traffic history location on the USB stick) still opens three pop-ups from it, to create,
   delete and rename a folder; httpd still has the functions behind them. Those six files stay;
   the rest of the AiDisk wizard goes.
4. Two pages hidden from the menu, both broken on stock as well, are no longer in the image:
   Notification (its notification-centre programs aren't built: "NTDB_info is not defined") and
   multiple LAN subnets (its script, js/subnet_rule.js, was never shipped). Nor is
   ajax_dms_status.asp: nothing asks for it, and its httpd function went with the media server.

Version 384.13_10-lean5.

Usage: 42-page-fixes.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
TOUCHED = []


def edit(path, old, new, what, count=1, marker=None):
    p = os.path.join(R, path)
    raw = open(p, "rb").read()
    text = raw.decode("utf-8")
    if (marker or new) in text and (marker or old not in text):
        print(f"  {what}: already applied"); return
    n = text.count(old)
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "wb").write(text.replace(old, new).encode("utf-8"))
    TOUCHED.append(path)
    print(f"  {what}: applied")


# 1. Wireless > General, this model's page: an empty channel list is "no list yet"
WL = "www/sysdep/RT-AC66U/www/Advanced_Wireless_Content.asp"
# (worded without the empty assignment itself, which the checks look for in served pages)
COMMENT = ("/* lean: httpd writes nothing here while a radio isn't answering (the 5 GHz module, the first\n"
           "   minute or two after boot), and an assignment with no value was a syntax error that stopped\n"
           "   this whole page, side menu included */\n")
OLD_COMMENT = ("/* lean: httpd writes nothing while a radio isn't answering (the 5 GHz module, the first minute\n"
               "   or two after boot); \"x = ;\" was a syntax error that stopped this whole page, side menu included */\n")
edit(WL,
     "wl_channel_list_2g = <% channel_list_2g(); %>;\n"
     "wl_channel_list_5g = <% channel_list_5g(); %>;\n",
     COMMENT +
     "wl_channel_list_2g = [<% channel_list_2g(); %>][0] || [];\n"
     "wl_channel_list_5g = [<% channel_list_5g(); %>][0] || [];\n",
     "Wireless page: channel lists may be empty", marker="wl_channel_list_5g = [<% channel_list_5g(); %>][0] || [];")
edit(WL, OLD_COMMENT, COMMENT, "Wireless page: comment reworded", marker="an assignment with no value was a syntax error")

CS = os.path.join(R, "www/sysdep/RT-AC66U/www/chanspec.js")
text = open(CS, encoding="utf-8").read()
new, n = re.subn(r"JSON\.parse\('(<% *[a-z0-9_]+\(\); *%>)'\)", r"JSON.parse('\1' || '[]')", text)
if n:
    open(CS, "w", encoding="utf-8").write(new)
    TOUCHED.append("www/sysdep/RT-AC66U/www/chanspec.js")
    print(f"  chanspec.js: {n} channel lists may be empty: applied")
elif "' || '[]')" in text:
    print("  chanspec.js: channel lists may be empty: already applied")
else:
    sys.exit("ERROR chanspec.js: no JSON.parse('<% ... %>') found")
# with no list, the channel box would offer only Auto, and an Apply in that minute or two would
# quietly turn a fixed 5 GHz channel into Auto: offer the saved channel instead (it is selected
# because it equals the saved value)
AUTO = '\t\t\t\t/*add "Auto" into the option list*/\t\t\n\t\t\t\tif(wl_channel_list_5g[0] != "0")\t\n'
edit("www/sysdep/RT-AC66U/www/chanspec.js", AUTO,
     "\t\t\t\t/* lean: while the 5 GHz module is still starting, httpd has no channel list yet: offer the\n"
     "\t\t\t\t   saved channel, so an Apply then doesn't quietly turn a fixed channel into Auto */\n"
     '\t\t\t\tif(based_modelid == "RT-AC87U" && wl_channel_list_5g.length == 0 && parseInt(cur))\n'
     "\t\t\t\t\twl_channel_list_5g = [cur];\n\n" + AUTO,
     "chanspec.js: saved 5 GHz channel kept while the module starts",
     marker="while the 5 GHz module is still starting, httpd")

# 2. FAQ links without a script from www.asus.com
FAQ_OLD = re.compile(r'\t"faqURL": function\(_faqNum, handler\)\{\n.*?\t\t\$\.ajax\(\{\n\t\t\turl: temp_URL_lang,\n'
                     r'\t\t\tdataType: "jsonp",\n.*?\n\t\t\}\);\n\t\},\n', re.S)
FAQ_NEW = ('\t"faqURL": function(_faqNum, handler){\n'
           '\t\t/* lean: the English FAQ link (the only language shipped). No JSONP request to www.asus.com,\n'
           '\t\t   which ran a script from there inside this admin page to check for a translated FAQ. */\n'
           '\t\tif(handler) handler("https://www.asus.com/support/FAQ/" + _faqNum);\n'
           '\t},\n')
HA = os.path.join(R, "www/js/httpApi.js")
text = open(HA, encoding="utf-8").read()
if FAQ_NEW in text:
    print("  FAQ links: already applied")
else:
    text, n = FAQ_OLD.subn(FAQ_NEW.replace("\\", "\\\\"), text)
    if n != 1:
        sys.exit(f"ERROR FAQ links: expected 1 faqURL with a JSONP request, found {n}")
    open(HA, "w", encoding="utf-8").write(text)
    TOUCHED.append("www/js/httpApi.js")
    print("  FAQ links: applied")

# 3 and 4. www/Makefile: keep the folder pop-ups, drop two dead hidden pages
edit("www/Makefile",
     "\trm -f $(INSTALLDIR)/www/Captive_Portal_Advanced_template.js.new\n"
     "\trm -rf $(INSTALLDIR)/www/aidisk\n",
     "\trm -f $(INSTALLDIR)/www/Captive_Portal_Advanced_template.js.new\n"
     "# lean (42): Tools > Other Settings' folder picker still uses the folder pop-ups and their pages\n"
     "\tfind $(INSTALLDIR)/www/aidisk -type f ! -name 'pop*Folder.asp' ! -name '*_sharedfolder.asp' -delete\n"
     "# lean (42): hidden from the menu and broken (notification centre not built; js/subnet_rule.js never shipped)\n"
     "\trm -f $(INSTALLDIR)/www/Advanced_Notification_Content.asp\n"
     "\trm -f $(INSTALLDIR)/www/Advanced_MultiSubnet_Content.asp\n"
     "# lean (42): the media server's status (its httpd function isn't built; nothing asks for it)\n"
     "\trm -f $(INSTALLDIR)/www/ajax_dms_status.asp\n",
     "folder pop-ups kept, three dead files removed", marker="# lean (42): Tools > Other Settings' folder picker")

VER = "release/src-rt-6.x.4708/version.conf"
v = open(os.path.join(LEAN, VER)).read()
m = re.search(r"(?m)^EXTENDNO=10-lean(\d+)", v)
if not m or int(m.group(1)) < 5:      # never lowers it
    open(os.path.join(LEAN, VER), "w").write(re.sub(r"(?m)^EXTENDNO=.*$", "EXTENDNO=10-lean5", v))
    subprocess.run(["git", "-C", LEAN, "add", VER], check=True)
print("  version: 384.13_10-lean5")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add", "-f"] + [os.path.join("release/src/router", p) for p in TOUCHED], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: web page fixes (Wireless page without the 5 GHz module, "
                    "FAQ links without asus.com scripts, folder pop-ups back, dead files); version 384.13_10-lean5"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
