#!/usr/bin/env bash
# The 3DS soak of one release, unattended: the stages of tools/arm11_soak.py in order, one verdict row per run in ROOT/RELEASE/rows.tsv.
#
#   scripts/arm11-soak.sh RELEASE INSTANCE ROOT HALL_CARD STAGE...
#   RELEASE us|eu|jp   INSTANCE a prepared instance (toa-prepare IMAGE --data INSTANCE)   ROOT where the runs go (OUTDIR of each: ROOT/RELEASE/NAME)
#   HALL_CARD a save directory with the post-Guy hall save (the one flow/to-engeve.flow starts from) in slot 1
#   STAGE chain    the full chain (hall save, Engeve, the inn save into slot 2, the night, a field fight) twice (the second with the item fight), headless, a SIGSTOP stall about every 15 minutes;
#                  the first one's save directory is the slot 2 card of the later stages (ROOT/RELEASE/slot2)
#         short    from the cards: hall load x3, slot 2 load x3, night x2, items x2, headless, stalls about every 2 minutes
#         stress   the short runs with a stall every 4 to 15 s, and the full chain with one every 45 s
#         window   the same short runs in a window (DISPLAY :0, SDL's Wayland driver) with stalls
#         wchain   the full chain in a window
# `nice -n 19 ionice -c3` is done by the tool. Nothing here is game data to keep: ROOT holds saves and pictures.
set -u
[ $# -ge 5 ] || { sed -n '2,13p' "${BASH_SOURCE[0]}" >&2; exit 2; }
rel="$1" inst="$2" root="$3" hall="$4"; shift 4
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
d="$root/$rel"; mkdir -p "$d"
n=0
run() { # NAME FLOW CARD ARGS...
  local name="$1" flow="$2" card="$3"; shift 3
  n=$((n + 1))
  python3 "$here/tools/arm11_soak.py" "$rel" "$flow" "$card" "$d/$name" --build "$inst" --seed "$n" "$@" >> "$d/rows.tsv" 2>> "$d/errors.txt"
}
for stage in "$@"; do
  case "$stage" in
    chain)
      run chain-1 engeve "$hall" --stall-every 900 --max-wall 9000
      [ -d "$d/slot2" ] || [ ! -e "$d/chain-1/saves/files/TOA_001/TOA_001" ] || cp -r "$d/chain-1/saves" "$d/slot2"
      run chain-2 engeve-items "$hall" --stall-every 900 --max-wall 9000 ;;
    short)
      for i in 1 2 3; do run hall-$i load-hall "$hall" --stall-every 25 --max-wall 400; done
      for i in 1 2 3; do run load2-$i load-slot2 "$d/slot2" --stall-every 25 --max-wall 400; done
      for i in 1 2; do run night-$i night "$d/slot2" --stall-every 120 --max-wall 3000; done
      for i in 1 2; do run items-$i items "$d/slot2" --stall-every 120 --max-wall 3000; done ;;
    stress)
      for i in 1 2 3 4; do run sh-$i load-hall "$hall" --stall-every 4 --max-wall 400; done
      for i in 1 2 3 4; do run sl2-$i load-slot2 "$d/slot2" --stall-every 4 --max-wall 400; done
      for i in 1 2; do run sn-$i night "$d/slot2" --stall-every 15 --max-wall 3000; done
      for i in 1 2; do run si-$i items "$d/slot2" --stall-every 15 --max-wall 3000; done
      run s-chain engeve "$hall" --stall-every 45 --max-wall 9000 ;;
    window)
      run w-hall load-hall "$hall" --window --stall-at 20 --stall-at 35 --max-wall 400
      run w-load2 load-slot2 "$d/slot2" --window --stall-every 25 --max-wall 400
      run w-night night "$d/slot2" --window --stall-every 120 --max-wall 3000
      run w-items items "$d/slot2" --window --stall-every 120 --max-wall 3000 ;;
    wchain)
      run w-chain engeve "$hall" --window --stall-every 900 --max-wall 9000 ;;
    *) echo "unknown stage $stage" >&2; exit 2 ;;
  esac
done
