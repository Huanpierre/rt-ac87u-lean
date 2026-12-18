#!/bin/bash
# Side-by-side emulator results of two images, test by test.
# Usage: 56-compare.sh <name-a> <name-b> [phase...]     e.g. 56-compare.sh stock lean main usb reboot
A=$1; B=$2; shift 2
PHASES=${*:-main security usb entware reboot legacy portiso upgrade}
for ph in $PHASES; do
  fa=/build/emu/$A/test-$ph.txt; fb=/build/emu/$B/test-$ph.txt
  [ -f "$fa" ] || [ -f "$fb" ] || continue
  echo "== $ph"
  printf '%-6s %-6s %s\n' "$A" "$B" "test"
  # test names in order of first appearance across both files
  cat "$fa" "$fb" 2>/dev/null | sed -nE 's/^(PASS|FAIL)  ([^(]*[^ (]).*/\2/p' | awk '!seen[$0]++' |
  while IFS= read -r t; do
    ra=$(grep -m1 -F "  $t" "$fa" 2>/dev/null | cut -c1-4); rb=$(grep -m1 -F "  $t" "$fb" 2>/dev/null | cut -c1-4)
    mark=""; [ "${ra:--}" != "${rb:--}" ] && mark="  <-- differs"
    printf '%-6s %-6s %s%s\n' "${ra:--}" "${rb:--}" "$t" "$mark"
  done
  grep -h '^RESULT' "$fa" "$fb" 2>/dev/null
done
# running programs (saved by the main phase)
pa=/build/emu/$A/procs.txt; pb=/build/emu/$B/procs.txt
if [ -f "$pa" ] && [ -f "$pb" ]; then
  echo "== programs running"
  echo "only in $A: $(comm -23 "$pa" "$pb" | tr '\n' ' ')"
  echo "only in $B: $(comm -13 "$pa" "$pb" | tr '\n' ' ')"
  echo "in both:    $(comm -12 "$pa" "$pb" | wc -l)"
fi
