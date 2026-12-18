#!/bin/bash
# Run a shell command on the emulated router's serial console and print its output.
# Usage: 53-emu-cmd.sh <name> '<command>' [timeout-seconds]
set -u
NAME=$1; CMD=$2; T=${3:-20}
W=/build/emu/$NAME; L=$W/console.log
tag="EMU$RANDOM$RANDOM"
start=$(wc -c < "$L")
# wrap in markers so the output can be cut out of the console log
printf '\necho %s-BEGIN; ( %s ) 2>&1; echo %s-END\n' "$tag" "$CMD" "$tag" |
  socat -t1 - UNIX-CONNECT:"$W/console.sock" >/dev/null
for _ in $(seq $((T * 2))); do
  tail -c +"$((start + 1))" "$L" | grep -aq "^$tag-END" && break
  sleep 0.5
done
tail -c +"$((start + 1))" "$L" | tr -d '\r' |
  awk -v b="$tag-BEGIN" -v e="$tag-END" '$0==b{p=1;next} $0==e{exit} p'
