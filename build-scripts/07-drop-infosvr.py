#!/usr/bin/env python3
"""Lean: don't build infosvr, ASUS's LAN discovery service (UDP 9999) for its app and
utilities. Its core (interface.c / prebuilt interface.o) is not in the public 384.13_10
source for RT-AC87U, and the service has a history of unauthenticated remote code execution
(CVE-2014-9583). rc starts it once at boot; with the binary absent that start just fails.
Idempotent."""
import sys

path = sys.argv[1] + "/release/src/router/Makefile"
src = open(path).read()
old, new = "\nobj-y += infosvr\n", "\n# lean: infosvr removed (see 07-drop-infosvr.py)\n"
if new in src:
    print("already applied"); sys.exit(0)
if src.count(old) != 1:
    sys.exit(f"expected 1 'obj-y += infosvr', found {src.count(old)}")
open(path, "w").write(src.replace(old, new))
print("patched", path)
