#!/usr/bin/env python3
"""Two faults found on the real router after flashing lean5 (December 2026). Both came from
removing a feature that code still needed depended on, and the emulator could not show either:
its kernel has the USB drivers built in, and no test read the client list.

1. USB stick never detected. rc's start_usb() loads the SCSI, USB storage and ext2/3/4 drivers
   only inside "#if defined(RTCONFIG_SAMBASRV) || defined(RTCONFIG_FTP)", so with Samba and FTP
   removed (NO_SAMBA/NO_FTP) the stick was seen on the bus but never became a disk: no Entware,
   no Diversion, no swap. The same guard wrapped the unmount in stop_usb() and the driver
   removal, so that shutdown path skipped its clean unmount (a reboot or firmware upgrade
   unmounts the stick through another path). All four now follow RTCONFIG_USB.
2. Network Map showed 0 clients. networkmap is ASUS's prebuilt binary (prebuild_arm_qtn), built
   with BWDPI, and it shares its client table with httpd through shared memory. The table
   (networkmap.h) has four BWDPI fields in the middle; httpd, rebuilt without BWDPI, left them
   out, so it read the client count and every entry after them at the wrong offsets. The
   fields stay in the table now, matching the binary that writes it.

Version 384.13_10-lean6.

Usage: 43-usb-clients-fix.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")
TOUCHED = []


def edit(path, old, new, what, count=1, marker=None):
    p = os.path.join(R, path)
    text = open(p, "rb").read().decode("utf-8")
    if (marker or new) in text and (marker or old not in text):
        print(f"  {what}: already applied"); return
    n = text.count(old)
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "wb").write(text.replace(old, new).encode("utf-8"))
    TOUCHED.append(path)
    print(f"  {what}: applied")


# 1. USB storage: start_usb(), remove_usb_storage_module(), remove_usb_module(), stop_usb()
edit("rc/usb.c",
     "#if defined(RTCONFIG_SAMBASRV) || defined(RTCONFIG_FTP)\n",
     "#if defined(RTCONFIG_SAMBASRV) || defined(RTCONFIG_FTP) || defined(RTCONFIG_USB)\t"
     "/* lean (43): USB storage without Samba/FTP (Entware) */\n",
     "USB storage drivers load and unload without Samba/FTP", count=4,
     marker="/* lean (43): USB storage without Samba/FTP (Entware) */")

# 2. The shared client table keeps the layout of the prebuilt networkmap that writes it
edit("networkmap/networkmap.h",
     "#if (defined(RTCONFIG_BWDPI) || defined(RTCONFIG_BWDPI_DEP))\n"
     "\tchar\t\tbwdpi_host[MAX_NR_CLIENT_LIST][32];\n",
     "/* lean (43): ASUS's prebuilt networkmap (prebuild_arm_qtn) is built with BWDPI and writes\n"
     "   these fields into the shared client table, so they stay without BWDPI too; otherwise httpd\n"
     "   reads the table at the wrong offsets and the Network Map lists no clients. */\n"
     "#if 1\n"
     "\tchar\t\tbwdpi_host[MAX_NR_CLIENT_LIST][32];\n",
     "client table layout matches the prebuilt networkmap",
     marker="/* lean (43): ASUS's prebuilt networkmap")

VER = "release/src-rt-6.x.4708/version.conf"
v = open(os.path.join(LEAN, VER)).read()
m = re.search(r"(?m)^EXTENDNO=10-lean(\d+)", v)
if not m or int(m.group(1)) < 6:      # never lowers it
    open(os.path.join(LEAN, VER), "w").write(re.sub(r"(?m)^EXTENDNO=.*$", "EXTENDNO=10-lean6", v))
    subprocess.run(["git", "-C", LEAN, "add", VER], check=True)
print("  version: 384.13_10-lean6")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add", "-f"] + [os.path.join("release/src/router", p) for p in TOUCHED], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: USB storage drivers without Samba/FTP, client table "
                    "layout of the prebuilt networkmap; version 384.13_10-lean6"], check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
