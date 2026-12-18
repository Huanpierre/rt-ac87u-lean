#!/usr/bin/env python3
"""Symbol-level link check of a firmware root filesystem.

For every ELF executable, every strong (non-weak) dynamic symbol it imports must be defined
by a library in its NEEDED closure. uClibc binds lazily, so a missing function only shows up
as a crash when it is first called; this finds it ahead of time. Shared libraries are
checked too, but their misses are reported separately: the program that loads one may
provide the symbol itself. Executables must also list libpthread before libc whenever any of
their libraries pulls libpthread in (uClibc's pthread stubs otherwise recurse: a crash).

Usage: 58-symcheck.py <rootfs> [nm] [-v]     (nm defaults to the router toolchain's)
Exit status 1 if any executable has an unresolved symbol.
"""
import os
import subprocess
import sys

RF = sys.argv[1].rstrip("/")
NM = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "-v" else (
    "/build/am-toolchains/brcm-arm-sdk/hndtools-arm-linux-2.6.36-uclibc-4.5.3/bin/"
    "arm-brcm-linux-uclibcgnueabi-nm")
READELF = NM[:-2] + "readelf"


def is_elf(p):
    try:
        with open(p, "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def dyn_info(p):
    needed, rpath = [], []
    for line in run(READELF, "-d", p).splitlines():
        if "(NEEDED)" in line:
            needed.append(line.split("[", 1)[1].rstrip("]"))
        elif "(RPATH)" in line or "(RUNPATH)" in line:
            rpath += line.split("[", 1)[1].rstrip("]").split(":")
    return needed, rpath


_defs = {}


def defined(p):
    if p not in _defs:
        s = set()
        for line in run(NM, "-D", "--defined-only", p).splitlines():
            parts = line.split()
            if len(parts) >= 3:
                s.add(parts[2].split("@")[0])
        _defs[p] = s
    return _defs[p]


def undefined_strong(p):
    out = set()
    for line in run(NM, "-D", "--undefined-only", p).splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "U":
            out.add(parts[1].split("@")[0])
    return out


def find_lib(name, rpath):
    for d in rpath + ["/lib", "/usr/lib"]:
        cand = RF + d + "/" + name
        if os.path.exists(cand):
            return os.path.realpath(cand)
    return None


def closure(p):
    seen, todo, missing = [], [p], []
    while todo:
        cur = todo.pop()
        needed, rpath = dyn_info(cur)
        for n in needed:
            lib = find_lib(n, rpath)
            if lib is None:
                missing.append(n)
            elif lib not in seen:
                seen.append(lib)
                todo.append(lib)
    return seen, missing


exe_bad, lib_bad, n_exe = {}, {}, 0
for root, _, files in os.walk(RF):
    for fn in files:
        p = os.path.join(root, fn)
        if os.path.islink(p) or not is_elf(p):
            continue
        rel = p[len(RF):]
        is_lib = ".so" in fn
        libs, missing_libs = closure(p)
        avail = set()
        for lib in libs:
            avail |= defined(lib)
        if is_lib:
            avail |= defined(p)
        miss = sorted(undefined_strong(p) - avail)
        if missing_libs:
            miss = [f"(lib {m})" for m in sorted(set(missing_libs))] + miss
        if not is_lib:
            n_exe += 1
            # uClibc: libpthread must precede libc in the program's own list, or libc's
            # pthread stubs recurse as soon as a library (e.g. OpenSSL 1.1) takes a lock
            direct = dyn_info(p)[0]
            if ("libc.so.0" in direct and any(l.endswith("/libpthread.so.0") or
                                              os.path.basename(l).startswith("libpthread")
                                              for l in libs)
                    and ("libpthread.so.0" not in direct or
                         direct.index("libpthread.so.0") > direct.index("libc.so.0"))):
                miss = ["(libpthread loaded after libc)"] + miss
        if miss:
            (lib_bad if is_lib else exe_bad)[rel] = miss

print(f"INFO  executables checked: {n_exe}")
for rel, miss in sorted(exe_bad.items()):
    print(f"FAIL  {rel}: {' '.join(miss[:12])}{' ...' if len(miss) > 12 else ''}")
print(f"INFO  {len(lib_bad)} libraries/plugins leave symbols to the program that loads them"
      f"{' (-v lists them)' if '-v' not in sys.argv else ''}")
if "-v" in sys.argv:
    for rel, miss in sorted(lib_bad.items()):
        print(f"INFO  {rel}: {' '.join(miss[:8])}{' ...' if len(miss) > 8 else ''}")
print(f"RESULT symcheck: {len(exe_bad)} executables with unresolved symbols")
sys.exit(1 if exe_bad else 0)
