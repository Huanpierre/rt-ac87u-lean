#!/usr/bin/env python3
"""Connection, memory and CPU tuning for many long-lived connections (chat apps on several PCs),
Diversion's large dnsmasq and Entware on the USB stick. Each change checked in the lean tree;
most come from Merlin 386, which runs the same Broadcom ARM platform.

1. Connection limit (ct_max): the old default, 300000, needs ~100 MB of kernel memory when the
   table fills (~340 bytes a tracked connection), more than this 256 MB router can spare, so it
   never protected anything: RAM ran out first. New default 65536 (~22 MB at most), 131072 the
   most allowed (rc and the web page). A router still holding the old default is moved over.
2. Connection lookup table: sized to the limit (a quarter of it, 4096..32768 buckets, 128 KB at
   most) instead of the kernel's ~4096, which leaves 16 connections in each bucket at 65536 and
   73 at 300000. A larger ct_hashsize set by hand still wins. Rebuilt only when the size changes.
3. nf_conntrack_tcp_be_liberal=1 (386, all Broadcom ARM): connections the hardware fast path
   (CTF/FA) carried skip the kernel's TCP window tracking, so when one falls back to the kernel
   its window is out of date and its packets are judged INVALID and dropped in FORWARD, cutting
   long-lived connections. Only out-of-window RSTs stay INVALID.
4. Room for 256 FTP/SIP/H.323/RTSP/PPTP expectations (386's setting; the kernel's own limit is
   fixed at boot from the table size, ~64).
5. Saved all-zero timeout strings are ignored (386): they would set every TCP/UDP timeout to 0.
6. vm.overcommit_ratio 100 (386; nvram vm_overcommit_ratio overrides): with strict accounting
   and the kernel's 50, programs could commit only half the RAM plus swap; dnsmasq with
   Diversion's lists forks a full copy for each DNS-over-TCP query, and Entware add-ons need room.
7. nf_conntrack_checksum=0 (OpenWrt's default): conntrack doesn't recompute the TCP/UDP checksum
   of every packet that misses the hardware fast path; the end hosts check it anyway. TCP
   timeouts and DNS limits: 39-second-review.py.

Usage: 36-tuning.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
R = os.path.join(LEAN, "release/src/router")


def edit(path, old, new, what, count=1):
    p = os.path.join(R, path)
    text = open(p, encoding="latin-1").read()
    n = text.count(old)
    if new and text.count(new) >= count and n <= count * new.count(old):
        print(f"  {what}: already applied"); return
    if n != count:
        sys.exit(f"ERROR {what}: expected {count} match(es) in {path}, found {n}")
    open(p, "w", encoding="latin-1").write(text.replace(old, new))
    print(f"  {what}: applied")


# 1. connection limit: default, the RT-AC87U's own init, the web page
edit("shared/defaults.c", '\t{ "ct_max", "300000", CKN_STR6,', '\t{ "ct_max", "65536", CKN_STR6,',
     "ct_max default")

p = os.path.join(R, "rc/init.c")
text = open(p, encoding="latin-1").read()
case = text.index("\n#ifdef RTAC87U\n\tcase MODEL_RTAC87U:\n")  # init_nvram's, not the other switches'
old = '\t\tif (!nvram_get("ct_max"))\n\t\t\tnvram_set("ct_max", "300000");\n'
new = '\t\tif (!nvram_get("ct_max"))\n\t\t\tnvram_set("ct_max", "65536");\t/* lean: see setup_conntrack */\n'
nxt = text.find("\n\tcase MODEL_", case + 20)
seg = text[case:nxt]
if new in seg:
    print("  ct_max for the RT-AC87U: already applied")
elif seg.count(old) == 1:
    open(p, "w", encoding="latin-1").write(text[:case] + seg.replace(old, new) + text[nxt:])
    print("  ct_max for the RT-AC87U: applied")
else:
    sys.exit(f"ERROR ct_max for the RT-AC87U: expected 1 match in its case, found {seg.count(old)}")

edit("www/Tools_OtherSettings.asp", "validator.numberRange(document.form.ct_max, 256, 300000)",
     "validator.numberRange(document.form.ct_max, 256, 131072)", "ct_max range on the web page")

# 1, 2, 4: limit, lookup table, expectations
edit("rc/common.c",
     '#ifdef LINUX26\n'
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_hashsize"));\n'
     '\ti = atoi(p);\n'
     '\tif (i >= 127) {\n'
     '\t\tf_write_string("/sys/module/nf_conntrack/parameters/hashsize", p, 0, 0);\n'
     '\t}\n'
     '\telse if (f_read_string("/sys/module/nf_conntrack/parameters/hashsize", buf, sizeof(buf)) > 0) {\n'
     "\t\tif (buf[strlen(buf)-1] == '\\n') buf[strlen(buf)-1] = '\\0';\n"
     '\t\tif (atoi(buf) > 0) nvram_set("ct_hashsize", buf);\n'
     '\t}\n'
     '#endif\n'
     '#ifdef LINUX26\n'
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_max"));\n'
     '\ti = atoi(p);\n'
     '\tif (i >= 128) {\n'
     '\t\tf_write_string("/proc/sys/net/nf_conntrack_max", p, 0, 0);\n'
     '\t}\n'
     '\telse if (f_read_string("/proc/sys/net/nf_conntrack_max", buf, sizeof(buf)) > 0) {\n'
     '\t\tif (atoi(buf) > 0) nvram_set("ct_max", buf);\n'
     '\t}\n'
     '#else\n',
     '#ifdef LINUX26\n'
     '\t/* lean: connection limit. 300000, the old default, needs ~100 MB of kernel memory when the\n'
     '\t   table fills, far more than this router can spare; 65536 (~22 MB at most) replaces it\n'
     '\t   and 131072 is the most allowed. */\n'
     '\ti = nvram_get_int("ct_max");\n'
     '\tif (i == 300000) i = 65536;\n'
     '\telse if (i > 131072) i = 131072;\n'
     '\tif (i >= 128 && i != nvram_get_int("ct_max")) nvram_set_int("ct_max", i);\n'
     '\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_max"));\n'
     '\ti = atoi(p);\n'
     '\tif (i >= 128) {\n'
     '\t\tf_write_string("/proc/sys/net/nf_conntrack_max", p, 0, 0);\n'
     '\t}\n'
     '\telse if (f_read_string("/proc/sys/net/nf_conntrack_max", buf, sizeof(buf)) > 0) {\n'
     '\t\tif (atoi(buf) > 0) nvram_set("ct_max", buf);\n'
     '\t\ti = atoi(buf);\n'
     '\t}\n'
     '\t/* lean: lookup table sized to the limit, a quarter of it (4096..32768 buckets, 128 KB at\n'
     "\t   most); the kernel's own ~4096 leaves 16 connections a bucket at 65536. A larger\n"
     '\t   ct_hashsize set by hand wins. The table is rebuilt only when its size changes. */\n'
     '\t{\n'
     '\t\tint hs = i / 4;\n'
     '\t\tif (hs < 4096) hs = 4096;\n'
     '\t\tif (hs > 32768) hs = 32768;\n'
     '\t\tif (nvram_get_int("ct_hashsize") > hs) hs = nvram_get_int("ct_hashsize");\n'
     '\t\ths = (hs + 1023) / 1024 * 1024;\t/* as the kernel rounds it (a page of buckets) */\n'
     '\t\tif (f_read_string("/sys/module/nf_conntrack/parameters/hashsize", buf, sizeof(buf)) > 0\n'
     '\t\t    && atoi(buf) != hs) {\n'
     '\t\t\tsnprintf(buf, sizeof(buf), "%d", hs);\n'
     '\t\t\tf_write_string("/sys/module/nf_conntrack/parameters/hashsize", buf, 0, 0);\n'
     '\t\t}\n'
     '\t}\n'
     '\t/* lean: from 386, room for FTP/SIP/H.323/RTSP/PPTP expectations (the kernel fixes its\n'
     '\t   own limit at boot from the table size, ~64); nvram ct_expect_max overrides */\n'
     '\tif (f_exists("/proc/sys/net/netfilter/nf_conntrack_expect_max")) {\n'
     '\t\ti = nvram_get_int("ct_expect_max");\n'
     '\t\tsnprintf(buf, sizeof(buf), "%d", (i >= 1 && i <= 4096) ? i : 256);\n'
     '\t\tf_write_string("/proc/sys/net/netfilter/nf_conntrack_expect_max", buf, 0, 0);\n'
     '\t}\n'
     '#else\n',
     "connection limit, lookup table, expectations")

# 3. be_liberal, at the end of setup_conntrack
edit("rc/common.c",
     '\t\tct_modprobe_r("pptp");\n\t\tct_modprobe_r("proto_gre");\n\t}\n}\n\nvoid setup_pt_conntrack(void)\n',
     '\t\tct_modprobe_r("pptp");\n\t\tct_modprobe_r("proto_gre");\n\t}\n\n'
     '\t/* lean: from 386 (all Broadcom ARM): connections the hardware fast path (CTF/FA) carried\n'
     "\t   skip the kernel's TCP window tracking, so when one falls back to the kernel its window is\n"
     '\t   stale and its packets are judged INVALID and dropped, cutting long-lived connections such\n'
     '\t   as chat apps. Only out-of-window RSTs stay INVALID. */\n'
     '\tf_write_string("/proc/sys/net/netfilter/nf_conntrack_tcp_be_liberal", "1", 0, 0);\n'
     # 7. (added after the second review)
     '\t/* lean: the end hosts check TCP/UDP checksums anyway; conntrack recomputing them costs CPU on\n'
     "\t   every packet that doesn't take the hardware fast path (OpenWrt's default) */\n"
     '\tf_write_string("/proc/sys/net/netfilter/nf_conntrack_checksum", "0", 0, 0);\n'
     '}\n\nvoid setup_pt_conntrack(void)\n',
     "TCP be_liberal, conntrack checksum off")

# 5. all-zero timeout strings
edit("rc/common.c",
     '\t\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_udp_timeout"));\n'
     '\t\tif (sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\n',
     '\t\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_udp_timeout"));\n'
     '\t\tif (strcmp(p, "0 0") && sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\t/* lean: 386 guard */\n',
     "zero UDP timeouts ignored")
edit("rc/common.c",
     '\t\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_timeout"));\n'
     '\t\tif (sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\n',
     '\t\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_timeout"));\n'
     '\t\tif (strcmp(p, "0 0") && sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\t/* lean: 386 guard */\n',
     "zero generic timeouts ignored (runtime)")
edit("rc/common.c",
     '\n\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_timeout"));\n'
     '\tif (sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\n',
     '\n\tsnprintf(p, sizeof(p), "%s", nvram_safe_get("ct_timeout"));\n'
     '\tif (strcmp(p, "0 0") && sscanf(p, "%u%u", &v[0], &v[1]) == 2) {\t/* lean: 386 guard */\n',
     "zero generic timeouts ignored (boot)")
edit("rc/common.c",
     '\tif (sscanf(p, "%u%u%u%u%u%u%u%u%u%u",\n',
     '\tif (strcmp(p, "0 0 0 0 0 0 0 0 0 0") && sscanf(p, "%u%u%u%u%u%u%u%u%u%u",\t/* lean: 386 guard */\n',
     "zero TCP timeouts ignored")

# 6. overcommit ratio
edit("rc/init.c",
     '\t\tf_write_string("/proc/sys/vm/overcommit_ratio", "100", 0, 0);\n\t}\n#endif\n',
     '\t\tf_write_string("/proc/sys/vm/overcommit_ratio", "100", 0, 0);\n\t}\n'
     '\telse {\n'
     "\t\t/* lean: from 386. Strict accounting with the kernel's ratio of 50 let programs commit\n"
     "\t\t   only half the RAM plus swap; dnsmasq with Diversion's lists forks a full copy for\n"
     '\t\t   each DNS-over-TCP query, and Entware add-ons need room. nvram vm_overcommit_ratio\n'
     '\t\t   (1..100) overrides. */\n'
     '\t\tchar ratio[8];\n'
     '\t\tint r = nvram_get_int("vm_overcommit_ratio");\n'
     '\t\tsnprintf(ratio, sizeof(ratio), "%d", (r >= 1 && r <= 100) ? r : 100);\n'
     '\t\tf_write_string("/proc/sys/vm/overcommit_ratio", ratio, 0, 0);\n'
     '\t}\n#endif\n',
     "overcommit ratio")

subprocess.run(["git", "-C", LEAN, "add"] + [f"release/src/router/{f}" for f in (
    "shared/defaults.c", "rc/init.c", "rc/common.c", "www/Tools_OtherSettings.asp")], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: connection and memory tuning (ct_max 65536, "
                    "sized hash, tcp_be_liberal, expect_max, zero-timeout guards, overcommit 100)"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True,
                     text=True).stdout.strip())
