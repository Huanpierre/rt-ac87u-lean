#!/usr/bin/env python3
"""Choices made after the second review (December 2026).

1. dnsmasq caches 10,000 names instead of 1,500 (router mode, the mode this router runs in; the
   AP-mode and Wi-Fi SON configurations keep theirs). With many devices and browser tabs the
   1,500-entry cache keeps evicting names still in use, so repeat lookups go back out to the
   ISP. 10,000 entries cost about 1-2 MB of RAM. Diversion's block list is a hosts file, not
   cache entries, so it is unaffected. dnsmasq accepts up to 5,000,000; a dnsmasq.postconf
   script can still change the line.

Kept as they were, by choice: the 2 h 4 min idle TCP timeout (39-second-review.py),
and UPnP, avahi and the SIP/H.323/RTSP helpers stay in the image.

Usage: 41-tweaks.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
TOUCHED = []


def edit(path, old, new, what, count=1):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    if text.count(new) >= count and old not in text:
        print(f"  {what}: already applied"); return
    n = text.count(old)
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    TOUCHED.append(path)
    print(f"  {what}: applied")


# 1. DNS cache, router mode (start_dnsmasq's main configuration)
edit("rc/services.c",
     '\t\t    "cache-size=%u\\n"\t\t// dns cache size\n'
     '\t\t    "min-port=%u\\n",\t\t// min port used for random src port\n'
     '\t\tdmservers, 1500, nvram_get_int("dns_minport") ? : 4096);\n',
     '\t\t    "cache-size=%u\\n"\t\t// dns cache size\n'
     '\t\t    "min-port=%u\\n",\t\t// min port used for random src port\n'
     '\t\tdmservers, 10000, nvram_get_int("dns_minport") ? : 4096);\t/* lean: 1500 kept evicting names in use */\n',
     "dnsmasq cache 10000 names")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add"] + [os.path.join("release/src/router", p) for p in TOUCHED], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: DNS cache 10000 names (owner's choice)"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
