#!/usr/bin/env python3
"""ASUS Router app couldn't find the router (found after flashing lean5, December 2026).

The app, and ASUS's Device Discovery utility, find a router by broadcasting a request to UDP
port 9999, which ASUS's infosvr answered. 07-drop-infosvr.py left infosvr out: its core isn't
in the public source, and it once ran any command it was sent (CVE-2014-9583). The app's
login and status calls work on lean (tested), but it never gets that far.

This builds lean's own discovery responder in its place, from discovery/lean_infosvr.c, as
/usr/sbin/infosvr so rc starts and stops it as before. It answers only the two "get info"
requests, only on the LAN bridge and from LAN addresses, at most 20 times a second. It runs
no commands and changes no settings. Its answer has ASUS's layout and values, minus the
features lean doesn't have (AiCloud, the app's remote-access tunnel).

It also keeps get_webdavInfo.asp, which 39 had removed with the AiCloud pages: it is the web
server's copy of the same details for ASUS's apps (model, firmware, MAC, capability flags),
read-only, and its handler is still built (RTCONFIG_USB). ASUS serves it without sign-in
(no auth function in its mime_handlers entry); lean serves it only after sign-in.

Usage: 45-discovery.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
HERE = os.path.dirname(os.path.abspath(__file__))
TOUCHED = []


def put(src, dst, what):
    new = open(os.path.join(HERE, "discovery", src), "rb").read().replace(b"\r\n", b"\n")
    p = os.path.join(R, dst)
    if os.path.exists(p) and open(p, "rb").read() == new:
        print(f"  {what}: already applied"); return
    open(p, "wb").write(new)
    TOUCHED.append(dst)
    print(f"  {what}: applied")


def edit(path, old, new, what, marker):
    p = os.path.join(R, path)
    text = open(p, "rb").read().decode("utf-8")
    if marker in text:
        print(f"  {what}: already applied"); return
    if text.count(old) != 1:
        sys.exit(f"ERROR {what}: expected 1 match in {path}, found {text.count(old)}")
    open(p, "wb").write(text.replace(old, new).encode("utf-8"))
    TOUCHED.append(path)
    print(f"  {what}: applied")


put("lean_infosvr.c", "infosvr/lean_infosvr.c", "discovery responder source")
put("Makefile", "infosvr/Makefile", "infosvr/Makefile builds only lean_infosvr.c")
edit("Makefile",
     "# lean: infosvr removed (see 07-drop-infosvr.py)\n",
     "# lean: infosvr removed (see 07-drop-infosvr.py)\n"
     "obj-y += infosvr\t# lean (45): own read-only discovery responder (infosvr/lean_infosvr.c)\n",
     "router Makefile builds it", marker="# lean (45): own read-only discovery responder")
edit("www/Makefile",
     "\trm -f $(INSTALLDIR)/www/get_webdavInfo.asp\n",
     "\t# lean (45): get_webdavInfo.asp kept, the apps' sign-in-only copy of the discovery details\n",
     "get_webdavInfo.asp kept", marker="# lean (45): get_webdavInfo.asp kept")
edit("httpd/web.c",
     '\t{ "get_webdavInfo.asp", "text/html", no_cache_IE7, do_html_post_and_get, do_ej, NULL },\n',
     '\t{ "get_webdavInfo.asp", "text/html", no_cache_IE7, do_html_post_and_get, do_ej, do_auth },'
     '\t/* lean (45): sign-in only (ASUS: none) */\n',
     "get_webdavInfo.asp only after sign-in", marker="/* lean (45): sign-in only (ASUS: none) */")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add", "-f"] + [os.path.join("release/src/router", p) for p in TOUCHED], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: own read-only ASUS discovery responder (UDP 9999) "
                    "so the ASUS Router app finds the router; get_webdavInfo.asp kept, sign-in only"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
