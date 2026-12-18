#!/usr/bin/env python3
"""The dark theme on add-on pages too. 37-theme.py links www/lean_theme.css from every page in
the firmware, but add-ons such as Diversion write their web page into /www/user (userN.asp) at
run time, so those pages kept the stock look. httpd now serves such a page with the same link
added before </head>, where the firmware's own pages have it: after the page's own stylesheets,
which keep their own classes (Diversion's counters and switches), while the menu, header and
settings tables match the rest of the web UI. Only add-on pages are touched: userN.asp, which
is how the menu opens them (the firmware has links /www/userN.asp -> user/userN.asp), and
user/<name>.asp; only if they have a </head> and no link to the theme yet; and the file itself
is not changed: httpd reads it into memory and serves a temporary copy. Anything unexpected (too
big, unreadable, no </head>, no room in /tmp) serves the page as before.
(The first version of this script matched only user/<name>.asp; re-running it upgrades that.)

Usage: 44-addon-theme.py /build/merlin-lean      (idempotent)
"""
import os, subprocess, sys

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


# the first version: matched user/<name>.asp only, not userN.asp as the menu opens the page
OLD_HEAD = r'''/* lean (44): pages an add-on (Diversion, scMerlin, ...) puts in /www/user at run time don't link
   the theme that every firmware page links before </head>, so they are served with it added there.
   Returns a temporary copy with the link, or NULL to serve the page as it is. */
static FILE *lean_addon_theme(const char *path)
{
	static const char link[] = "<link rel=\"stylesheet\" type=\"text/css\" href=\"/lean_theme.css\">\n";
	const char *name = path + 5;
	FILE *in, *out = NULL;
	char *buf = NULL, *head;
	size_t len;
	long n;

	if (strncmp(path, "user/", 5) || strchr(name, '/') || (len = strlen(name)) < 5 ||
	    strcasecmp(name + len - 4, ".asp"))
		return NULL;
	if (!(in = fopen(path, "r")))
		return NULL;
'''
NEW_HEAD = r'''/* lean (44): pages an add-on (Diversion, scMerlin, ...) puts in /www/user at run time don't link
   the theme that every firmware page links before </head>, so they are served with it added there.
   The menu opens them as userN.asp (the firmware links /www/userN.asp to user/userN.asp);
   user/<name>.asp counts too. */
static int lean_addon_page(const char *path)
{
	const char *p;
	size_t len = strlen(path);

	if (len < 5 || strcasecmp(path + len - 4, ".asp"))
		return 0;
	if (strncmp(path, "user/", 5) == 0)
		return strchr(path + 5, '/') == NULL;
	if (strncmp(path, "user", 4))
		return 0;
	for (p = path + 4; *p >= '0' && *p <= '9'; p++)
		;
	return p > path + 4 && p == path + len - 4;
}

/* A temporary copy of an add-on page with the theme link, or NULL to serve the page as it is. */
static FILE *lean_addon_theme(const char *path)
{
	static const char link[] = "<link rel=\"stylesheet\" type=\"text/css\" href=\"/lean_theme.css\">\n";
	FILE *in, *out = NULL;
	char *buf = NULL, *head;
	long n;

	if (!lean_addon_page(path) || !(in = fopen(path, "r")))
		return NULL;
'''
HELPER = "\n" + NEW_HEAD + r'''	if (fseek(in, 0, SEEK_END) == 0 && (n = ftell(in)) > 0 && n < 512 * 1024 &&
	    fseek(in, 0, SEEK_SET) == 0 && (buf = malloc(n + 1)) != NULL &&
	    fread(buf, 1, n, in) == (size_t) n) {
		buf[n] = '\0';
		for (head = buf; (head = strchr(head, '<')) != NULL; head++)
			if (strncasecmp(head, "</head", 6) == 0)
				break;
		if (head && !strstr(buf, "lean_theme.css") && (out = tmpfile()) != NULL) {
			fwrite(buf, 1, head - buf, out);
			fputs(link, out);
			fwrite(head, 1, n - (head - buf), out);
			if (fflush(out) != 0 || ferror(out)) {
				fclose(out);
				out = NULL;
			} else
				rewind(out);
		}
	}
	free(buf);
	fclose(in);
	return out;
}

'''

if OLD_HEAD in open(os.path.join(R, "httpd/ej.c"), "rb").read().decode("utf-8"):
    edit("httpd/ej.c", OLD_HEAD, NEW_HEAD, "add-on pages also as the menu opens them, userN.asp (upgrade)")
edit("httpd/ej.c",
     "#include <string.h>\n#include <ctype.h>\n",
     "#include <string.h>\n#include <strings.h>\t/* lean (44) */\n#include <ctype.h>\n",
     "strings.h for strncasecmp")
edit("httpd/ej.c",
     "// This translation engine can not process <%...%> interlace with <#...#>\nvoid\ndo_ej(char *path, FILE *stream)\n",
     HELPER.lstrip("\n") + "// This translation engine can not process <%...%> interlace with <#...#>\nvoid\ndo_ej(char *path, FILE *stream)\n",
     "add-on page theme helper", marker="static FILE *lean_addon_theme(const char *path)")
edit("httpd/ej.c",
     '\tif (!(fp = fopen(path, "r")))\n\t\treturn;\n\n#ifdef TRANSLATE_ON_FLY\n\t// Load dictionary file',
     '\tif (!(fp = lean_addon_theme(path)) && !(fp = fopen(path, "r")))\t/* lean (44) */\n\t\treturn;\n\n'
     '#ifdef TRANSLATE_ON_FLY\n\t// Load dictionary file',
     "do_ej serves add-on pages with the theme",
     marker="fp = lean_addon_theme(path)")

if TOUCHED:
    subprocess.run(["git", "-C", LEAN, "add", "-f"] + [os.path.join("release/src/router", p) for p in TOUCHED], check=True)
if subprocess.run(["git", "-C", LEAN, "diff", "--cached", "--quiet"]).returncode:
    subprocess.run(["git", "-C", LEAN, "-c", "user.name=build", "-c", "user.email=build@localhost",
                    "commit", "-qm", "RT-AC87U lean: add-on pages (Diversion's userN.asp, user/*.asp) served with the dark theme"],
                   check=True)
print(subprocess.run(["git", "-C", LEAN, "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
