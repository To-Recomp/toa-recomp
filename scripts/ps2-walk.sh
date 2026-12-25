#!/usr/bin/env bash
# Plays a chain of input scripts (config/ps2-input) on a scratch build and takes a screenshot at every script boundary, so a walk that diverges
# (the undub, a new release) shows at which script the picture stops matching the one of the US walk.
#
#   scripts/ps2-walk.sh GAME_RUN EXE ISO CARD OUTDIR [--jp|--undub] [--lead SECONDS] [--tail SECONDS] SCRIPT... [-- game_run options...]
#
# SCRIPT is a name in config/ps2-input without `.txt` (`continue ramdas to-guy-scene ...`); `--jp` reads the `-jp` copy of each, `--undub` the `-undub` copy (the undub needs its own walk from the Ramdas talk on; `continue` has no copy: it is the same there). CARD is
# copied to OUTDIR/card.ps2 (the run writes to the copy). For every script one picture is taken `--lead` seconds (default 3) after its last event,
# named OUTDIR/NN-script.png (the guest time is in the name of the log line `screenshot ... at`), plus one picture `--tail` seconds after the
# last script (default 5). The run stops there. The log is OUTDIR/err.txt (speed lines and control output), stdout OUTDIR/out.txt.
# Nothing is written outside OUTDIR; pictures are game output, keep them out of git.
set -euo pipefail
[ $# -ge 6 ] || { sed -n 2,13p "${BASH_SOURCE[0]}" >&2; exit 2; }
run="$1" exe="$2" iso="$3" card="$4" out="$5"; shift 5
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sfx="" lead=3 tail=5 names=() extra=()
while [ $# -gt 0 ]; do
  case "$1" in
    --jp) sfx="-jp"; shift ;;
    --undub) sfx="-undub"; shift ;;
    --lead) lead="$2"; shift 2 ;;
    --tail) tail="$2"; shift 2 ;;
    --) shift; extra=("$@"); break ;;
    *) names+=("$1"); shift ;;
  esac
done
mkdir -p "$out"
cp "$card" "$out/card.ps2"
args=() n=0 last=0
for name in "${names[@]}"; do
  f="$here/config/ps2-input/$name$sfx.txt"
  [ -f "$f" ] || [ "$sfx" != -undub ] || f="$here/config/ps2-input/$name.txt"
  [ -f "$f" ] || { echo "no $f" >&2; exit 2; }
  args+=(--script "$f")
  n=$((n + 1))
  # the end of a script: the largest start + duration (the first two numbers after the button, or after the two stick axes)
  end=$(awk 'function sec(x) { if (x ~ /f$/) { sub(/f$/, "", x); return x / 59.94 } return x + 0 }
             { sub(/#.*/, ""); if (NF < 4) next; i = ($1 == "press") ? 3 : 4; t = sec($i); d = sec($(i + 1))
               if ($(NF - 1) == "until") t = sec($NF)
               if (t + d > m) m = t + d } END { printf "%.2f", m }' "$f")
  last=$(awk -v a="$end" -v b="$last" 'BEGIN { print (a > b ? a : b) }')
  args+=(--screenshot "$(awk -v a="$last" -v l="$lead" 'BEGIN { printf "%.2f", a + l }')" "$out/$(printf %02d "$n")-$name.png")
done
stop=$(awk -v a="$last" -v l="$tail" 'BEGIN { printf "%.2f", a + l }')
exec nice -n 19 ionice -c3 "$run" "$exe" --iso "$iso" --memcard "$out/card.ps2" --headless --gs gl "${args[@]}" --stop-at "$stop" --speed "${extra[@]}" \
  >"$out/out.txt" 2>"$out/err.txt"
