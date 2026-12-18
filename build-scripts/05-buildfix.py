#!/usr/bin/env python3
"""Build fixes needed to compile Merlin 384.13_10 for RT-AC87U from the public GitHub source.

Usage: python3 05-buildfix.py <tree>
These change no behaviour; they replace references to Broadcom-confidential headers that
are absent from the public repository, the same way Merlin did in later (386) releases.
"""
import sys

root = sys.argv[1].rstrip("/")

# rc/sysdeps/init-broadcom.c includes <d11.h> only for the PHY type numbers used by
# WLCONF_PHYTYPE2STR. Merlin 386 defines them locally; do the same.
f = f"{root}/release/src/router/rc/sysdeps/init-broadcom.c"
old = "#ifdef RTCONFIG_BCMWL6\n#include <d11.h>\n"
new = """#ifdef RTCONFIG_BCMWL6
/* phy types, PhyVersion:PhyType field (from Merlin 386; replaces confidential d11.h) */
#define PHY_TYPE_A              0       /* A-Phy value */
#define PHY_TYPE_B              1       /* B-Phy value */
#define PHY_TYPE_G              2       /* G-Phy value */
#define PHY_TYPE_N              4       /* N-Phy value */
#define PHY_TYPE_LP             5       /* LP-Phy value */
#define PHY_TYPE_SSN            6       /* SSLPN-Phy value */
#define PHY_TYPE_HT             7       /* 3x3 HTPhy value */
#define PHY_TYPE_LCN            8       /* LCN-Phy value */
#define PHY_TYPE_LCNXN          9       /* LCNXN-Phy value */
#define PHY_TYPE_LCN40          10      /* LCN40-Phy value */
#define PHY_TYPE_AC             11      /* AC-Phy value */
#define PHY_TYPE_NULL           0xf     /* Invalid Phy value */
"""
s = open(f).read()
if new in s:
    print("d11.h fix: already applied")
elif s.count(old) == 1:
    open(f, "w").write(s.replace(old, new))
    print("d11.h fix: applied to rc/sysdeps/init-broadcom.c")
else:
    sys.exit("d11.h fix: expected include not found")
