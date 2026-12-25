#!/usr/bin/env bash
# Plays a flow (config/ps2-input/flow/NAME.flow: `waitlog`/`play`/`clear` lines, see tools/flow_build.py --ps2) on a scratch build, headless, and takes the
# screenshots the flow asks for (`screenshot FILE` lines). The flow starts each part when the game logs the map it belongs to, so a random battle or a slow
# load moves the parts with it; a map that does not come in time ends the run with status 4 and the log says which.
#
#   scripts/ps2-flow.sh GAME_RUN EXE ISO CARD OUTDIR NAME [--jp|--undub] [-- game_run options...]
#
# A flow may start with `include NAME` (a flow of the same folder, e.g. `include continue-slot2`; its `-jp` or `-undub` copy when the run has that option and the copy exists): the line is replaced by that file before the run.
# CARD is copied to OUTDIR/card.ps2 (the run writes to the copy). The flow is read from the repository root, so the `play` paths in it are relative to it; every
# `screenshot` line writes below OUTDIR (the flow names it `OUT/NAME.png`, `OUT` is replaced). The log is OUTDIR/err.txt (guest lines with their time:
# `[ee @ SECONDS] TEXT`, speed lines, control output), stdout OUTDIR/out.txt. Nothing is written outside OUTDIR; pictures are game output, keep them out of git.
set -euo pipefail
[ $# -ge 6 ] || { sed -n 2,11p "${BASH_SOURCE[0]}" >&2; exit 2; }
run="$1" exe="$2" iso="$3" card="$4" out="$5" name="$6"; shift 6
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sfx="" extra=()
while [ $# -gt 0 ]; do
  case "$1" in
    --jp) sfx="-jp"; shift ;;
    --undub) sfx="-undub"; shift ;;
    --) shift; extra=("$@"); break ;;
    *) echo "unknown argument $1" >&2; exit 2 ;;
  esac
done
flow="$here/config/ps2-input/flow/$name$sfx.flow"
[ -f "$flow" ] || [ "$sfx" != -undub ] || flow="$here/config/ps2-input/flow/$name.flow"
[ -f "$flow" ] || { echo "no $flow" >&2; exit 2; }
mkdir -p "$out"
cp "$card" "$out/card.ps2"
cd "$here"
# `include FLOW` (a name below config/ps2-input/flow) is replaced by that file, so a route starts with `include continue-slot2`; `screenshot OUT/x.png` writes into OUTDIR
expand() { while IFS= read -r l || [ -n "$l" ]; do case "$l" in "include "*) f="config/ps2-input/flow/${l#include }$sfx.flow"; [ -f "$f" ] || f="config/ps2-input/flow/${l#include }.flow"; expand "$f" ;; *) printf '%s\n' "$l" ;; esac; done <"$1"; }
expand "$flow" | sed "s#^\(screenshot \)OUT/#\1$out/#" >"$out/$name.flow"
exec nice -n 19 ionice -c3 "$run" "$exe" --iso "$iso" --memcard "$out/card.ps2" --headless --gs gl --control "$out/$name.flow" --log-times --speed "${extra[@]}" \
  >"$out/out.txt" 2>"$out/err.txt"
