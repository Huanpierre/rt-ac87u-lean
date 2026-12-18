#!/usr/bin/env python3
"""Remove unused features from the RT-AC87U build (Merlin 384.13_x tree).

Usage: python3 10-strip-features.py /build/merlin-lean
Edits target.mak (build switches) and dictctrl.txt (web UI languages) in place.
"""
import re
import sys

root = sys.argv[1].rstrip("/")
tmak = f"{root}/release/src-rt-6.x.4708/target.mak"
dictctrl = f"{root}/release/src/router/tools/Lnx_AsusWrtDictPrep/dictctrl.txt"

# Switches removed from the RT-AC87U target, and why
REMOVE = {
    "SAMBA3":         "Samba file sharing",
    "NFS":            "NFS file sharing",
    "TIMEMACHINE":    "Time Machine backups (needs Samba)",
    "MEDIASRV":       "DLNA / iTunes media servers",
    "WEBDAV":         "AiCloud (WebDAV)",
    "SMARTSYNCBASE":  "AiCloud Smart Sync",
    "NATNL_AICLOUD":  "AiCloud remote tunnel",
    "APP":            "Download Master app installer",
    "BWDPI":          "Trend Micro: AiProtection, Adaptive QoS, Traffic Analyzer",
    "TOR":            "Tor",
    "SNMPD":          "SNMP",
    "ACCEL_PPTPD":    "PPTP VPN server",
    "PRINTER":        "USB printer server",
    "NTFS":           "Tuxera NTFS driver (Entware needs ext2/3/4)",
    "HFS":            "Tuxera HFS+ driver",
    "OPENVPN":        "OpenVPN client/server (not used)",
    "DNSPRIVACY":     "DNS-over-TLS / Stubby (not used)",
    # Asus closed-source binaries linked against OpenSSL 1.0.2u (EOL 2019); removing them
    # lets OpenSSL 1.0.2 go entirely. The ASUS Router app still works on the LAN.
    "NATNL_AIHOME":   "ASUS Router app remote-access tunnel (aaews, mastiff, asusnatnl)",
    "NOTIFICATION_CENTER": "Push/email notification centre (nt_center, wb)",
    "LETSENCRYPT":    "Let's Encrypt helper for DDNS certificates (libletsencrypt)",
}
ADD = 'NO_SAMBA=y NO_FTP=y'

text = open(tmak).read()
m = re.search(r"^export RT-AC87U :=.*?(?<!\\)\n", text, re.S | re.M)
if not m:
    sys.exit("RT-AC87U block not found in target.mak")
block = m.group(0)
flat = re.sub(r"\\\n\s*", " ", block).strip()
head, opts = flat.split(":=", 1)
tokens = re.findall(r'[A-Z0-9_]+=(?:"[^"]*"|\S+)', opts)

kept, removed = [], []
for t in tokens:
    key = t.split("=", 1)[0]
    (removed if key in REMOVE else kept).append(t)
if ADD.split()[0] not in opts:
    kept += ADD.split()

# Re-wrap at ~6 options per line, matching the file's style
lines = [" ".join(kept[i:i + 6]) for i in range(0, len(kept), 6)]
new_block = head.rstrip() + " := " + " \\\n\t\t".join(lines) + "\n"
open(tmak, "w").write(text.replace(block, new_block))

for t in removed:
    k = t.split("=", 1)[0]
    print(f"removed {t:<22} {REMOVE[k]}")
print(f"added   {ADD}")

# English-only web UI for RT-AC87U
d = open(dictctrl).read()
d2, n = re.subn(r"(\[MODEL\]\nRT-AC87U\n)[^\n]+", r"\1EN", d)
if n != 1:
    sys.exit("RT-AC87U entry not found in dictctrl.txt")
open(dictctrl, "w").write(d2)
print("web UI languages: EN only")
