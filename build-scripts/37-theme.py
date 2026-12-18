#!/usr/bin/env python3
"""Modern dark theme for the web UI: theme/lean_theme.css becomes www/lean_theme.css and every
page links it last in its <head>, so it only restyles (dark slate page, header and menu, lighter
content cards, flat buttons, rounded dark inputs, system font); no page script depends on it.
Remove the file from the image, or this commit, to get the stock look back. (An earlier version
was a light theme; re-running this replaces its graph styles.)

Pages patched: every .asp/.htm/.html under www that has a </head>, including this model's
sysdep overrides (other models' sysdep folders are left alone; the build doesn't use them).
The two live graphs (tm.svg, fan.svg) get a matching style block of their own.

Usage: 37-theme.py /build/merlin-lean      (idempotent)
"""
import os, re, subprocess, sys

LEAN = sys.argv[1] if len(sys.argv) > 1 else "/build/merlin-lean"
WWW = os.path.join(LEAN, "release/src/router/www")
HERE = os.path.dirname(os.path.abspath(__file__))
LINK = b'<link rel="stylesheet" type="text/css" href="/lean_theme.css">'
MODEL = "RT-AC87U"

# 1. the stylesheet
src = open(os.path.join(HERE, "theme", "lean_theme.css"), "rb").read().replace(b"\r\n", b"\n")
dst = os.path.join(WWW, "lean_theme.css")
if os.path.exists(dst) and open(dst, "rb").read() == src:
    print("  www/lean_theme.css: up to date")
else:
    open(dst, "wb").write(src)
    print("  www/lean_theme.css: written")

# 2. link it from every page, except the Quick Internet Setup wizard: it has a layout of its own
#    (only seen after a factory reset) and keeps the stock look rather than a half-themed one
def excluded(relpath):
    return (relpath.startswith(("qis/", "qis_m/")) or
            os.path.basename(relpath) in ("QIS_wizard.htm", "QIS_wizard_m.htm", "MobileQIS_Login.asp"))

changed, already, skipped, unlinked = [], 0, 0, 0
linked_targets = []     # this model's sysdep pages are often symlinks into another model's folder
def tracked(p):         # the file git must commit: the symlink's target, not the link
    return os.path.relpath(os.path.realpath(p), os.path.realpath(LEAN)).replace(os.sep, "/")
for root, dirs, files in os.walk(WWW):
    rel = os.path.relpath(root, WWW).replace(os.sep, "/")
    if rel == "sysdep":
        dirs[:] = [d for d in dirs if d == MODEL]
    for f in files:
        if not f.lower().endswith((".asp", ".htm", ".html")):
            continue
        p = os.path.join(root, f)
        data = open(p, "rb").read()
        if excluded(os.path.relpath(p, WWW).replace(os.sep, "/")):
            if LINK in data:            # linked by an earlier version of this script
                data = re.sub(re.escape(LINK) + rb"\r?\n", b"", data)
                open(p, "wb").write(data)
                changed.append(tracked(p)); unlinked += 1
            continue
        if b"lean_theme.css" in data:
            if os.path.islink(p):       # earlier versions added the link and not its target
                linked_targets.append(tracked(p))
            already += 1; continue
        m = re.search(rb"</head\s*>", data, re.I)
        if not m:
            skipped += 1; continue      # fragments and ajax replies: no <head>
        nl = b"\r\n" if b"\r\n" in data[:4096] else b"\n"
        data = data[:m.start()] + LINK + nl + data[m.start():]
        open(p, "wb").write(data)
        changed.append(tracked(p))
print(f"  pages linked: {len(changed) - unlinked} now, {already} already; {skipped} without a <head> left alone; "
      f"setup wizard pages left in the stock look ({unlinked} unlinked now)")

# 3. the live graphs are SVG documents of their own (Traffic Monitor, temperatures), which the
#    page stylesheet can't reach: same look through a style block at their end. CSS outranks
#    the drawing attributes, so the scripts inside are untouched. The data lines keep ASUS's
#    bright colours, drawn for a dark graph.
SVG_MARK = "/* lean theme: modern dark */"
SVG_COMMON = """
#background { fill: #0b111c; }
line[stroke="rgb(255,255,255)"] { stroke: #ffffff; stroke-opacity: 0.10; }
text { fill: #9aabbf; }
.tickH { fill: #7cb0ff; }
#crossX, #crossY { stroke: #e6edf5; }
#pointText, #crossText, #crossTime { fill: #e6edf5; }
.back, #pointTextBack { fill: #172131; opacity: 0.92; }
"""
SVG_EXTRA = {
    "fan.svg": """#polyCoreTmp_2 { stroke-width: 1.5; }
#polyCoreTmp_5 { stroke-width: 1.5; }
#polyCoreTmp_cpu { stroke-width: 1.5; }
""",
}
# a block from any version of this script (the first one was a light theme)
OLD_BLOCK = re.compile(rb"<style type='text/css'><!\[CDATA\[\r?\n/\* lean [^*]*\*/.*?\]\]></style>\r?\n", re.S)
for name in ("tm.svg", "fan.svg"):
    for p in (os.path.join(WWW, name), os.path.join(WWW, "sysdep", MODEL, "www", name)):
        if not os.path.exists(p):
            continue
        data = open(p, "rb").read()
        nl = b"\r\n" if b"\r\n" in data[:4096] else b"\n"
        block = ("<style type='text/css'><![CDATA[\n" + SVG_MARK + SVG_COMMON +
                 SVG_EXTRA.get(name, "") + "]]></style>\n").replace("\n", nl.decode()).encode()
        if block in data:
            print(f"  {name}: already themed"); continue
        data, old = OLD_BLOCK.subn(b"", data)
        end = data.rfind(b"</svg>")
        if end < 0:
            sys.exit(f"ERROR {p}: no </svg>")
        open(p, "wb").write(data[:end] + block + data[end:])
        changed.append(tracked(p))
        print(f"  {name}: themed" + (" (earlier style block replaced)" if old else ""))

subprocess.run(["git", "-C", LEAN, "add", "-f", "release/src/router/www/lean_theme.css"] + changed + linked_targets, check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: modern dark web UI theme (www/lean_theme.css, linked from every page)"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
