#!/bin/bash
# A git checkout gives every file the same arbitrary mtime order, so make may decide that the
# shipped, pre-generated autotools files (aclocal.m4, configure, Makefile.in, config.h.in) are
# older than their sources and try to rerun the exact automake version that generated them
# (e.g. aclocal-1.15), which this host doesn't have. Restore the order they were generated in.
# Only mtimes change; file contents and git status are untouched.
# Usage: 08-autotools-timestamps.sh <tree>
set -eu
R=$1/release/src/router
n=0
while IFS= read -r ac; do
  d=$(dirname "$ac")
  [ -f "$d/configure" ] || continue
  find "$d" -name aclocal.m4 -not -path "*/.git/*" -exec touch {} +; sleep 0.01
  find "$d" \( -name configure -o -name config.h.in -o -name 'config.in' \) -not -path "*/.git/*" -exec touch {} +; sleep 0.01
  find "$d" -name Makefile.in -not -path "*/.git/*" -exec touch {} +
  n=$((n+1))
done < <(find "$R" -maxdepth 3 \( -name configure.ac -o -name configure.in \) -not -path "*/.git/*")
echo "refreshed autotools timestamps in $n packages"
