#!/usr/bin/env bash
# Plays the first battle of Tales of the Abyss (PS2 US, undub) on a scratch build, by poking memory to skip the story that leads to it.
#
#   [SHIFT=SECONDS BATTLE=battle-undub.txt] scripts/ps2-poked-battle.sh GAME_RUN EXE ISO OUTDIR [game_run options...]
#
# GAME_RUN is the runner from scripts/ps2-scratch.sh, EXE the executable it was built from, ISO the disc image; OUTDIR gets the memory card, the log
# and the screenshots (every few seconds from 178 s). Nothing is written elsewhere. Addresses are those of the US build (SLUS_213.86, shared by the undub);
# JP differs. The pokes, all of them stand-ins for steps a player does by playing, and why:
#   50 s    the name pointer of map 103 (Luke's bedroom, entry of 20 bytes in the map table at 0xbbcecc) is set to "riv_d01": the new game loads the river dungeon.
#   118 s   13 words that hold the current map number 103 are set to 463 (riv_d01's own entry): the dungeon's enemy data are looked up by map number, with 103 the
#           game says "enemy data break!!!" six times and fights with broken enemies (and a memory overlap follows).
#   180 s ...  Luke's current HP in the battle record (0x15eb378, a heap address that holds for this run only) is kept at its maximum, the four enemy records
#           below it (0x600 apart) get HP 1.
set -euo pipefail
[ $# -ge 4 ] || { sed -n 2,5p "${BASH_SOURCE[0]}" >&2; exit 2; }
run="$1" exe="$2" iso="$3" out="$4"; shift 4
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$out"; rm -f "$out/card.ps2"
args=(--poke-at 50 0xbbd6d8 0xbc1274)
for a in 0x52d6cc 0x537f98 0x563240 0x57e584 0x57ff28 0x580658 0x5817c8 0x59cd94 0x5bd598 0x5bdd5c 0x5c0db0 0x5c1230 0x5d7ae0; do args+=(--poke-at 118 "$a" 463); done
# The first contact with a monster comes at a different second on different builds: SHIFT (seconds, default 0; undub: -30) moves everything after it, and
# the battle script is battle.txt moved the same way (config/ps2-input/battle-undub.txt for -30).
shift_s="${SHIFT:-0}" battle="${BATTLE:-battle.txt}"
at() { awk -v t="$1" -v s="$shift_s" 'BEGIN { printf "%g", t + s }'; }
for t in 180 182 184 186 188 190 192 194; do args+=(--poke-at "$(at $t)" 0x15eb378 274); done
for t in 182.5 184 186 190 196; do for a in 0x15e9878 0x15e9e78 0x15ea478 0x15eaa78; do args+=(--poke-at "$(at $t)" "$a" 1); done; done
for t in 178 182 186 189 191 192 193 194 196 200 204; do args+=(--screenshot "$(at $t)" "$out/s$(at $t).png"); done
exec nice -n 19 "$run" "$exe" --iso "$iso" --memcard "$out/card.ps2" --headless --gs gl --script "$here/config/ps2-input/new-game.txt" \
  --script "$here/config/ps2-input/$battle" "${args[@]}" --stop-at "$(at 206)" --speed "$@" >"$out/out.txt" 2>"$out/err.txt"
