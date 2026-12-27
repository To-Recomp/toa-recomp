#!/usr/bin/env bash
# Plays a flow in a real window on the desktop (Wayland SDL driver by default) and listens to what the sound server plays: a window capture every
# INTERVAL seconds, the monitor of the default sink recorded with parec, checked with ps2recomp's scripts/wav-check.py, the runner's speed lines.
#
#   scripts/ps2-window.sh GAME_RUN EXE ISO CARD OUTDIR FLOW SECONDS [--jp|--undub] [-- game_run options...]
#
# FLOW is a name in config/ps2-input/flow (`continue-slot2`, `tataroo-engeve`); the flow is expanded like scripts/ps2-flow.sh does and ends the run at SECONDS
# of wall time if it has not ended (the run is stopped with SIGTERM, the game's own PID). Environment: SDL_VIDEODRIVER (default wayland), DISPLAY (default :0),
# INTERVAL (default 20), FOCUS (0: do not raise the game window before a capture), CAPTURE (a command that writes the window to the file given as its last argument; default: spectacle -b -n -a -o, the active window).
# The window is a normal one on the user's desktop for that long: nothing here moves or closes any other window (the game's own window is made the active one before a capture). Files: window-N.png, sink.wav (parec, 48 kHz s16 stereo),
# levels.txt, err.txt, out.txt. Pictures and recordings are game output: keep them out of git.
set -euo pipefail
[ $# -ge 7 ] || { sed -n 2,12p "${BASH_SOURCE[0]}" >&2; exit 2; }
run="$1" exe="$2" iso="$3" card="$4" out="$5" name="$6" secs="$7"; shift 7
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
interval="${INTERVAL:-20}"
mkdir -p "$out"; cp "$card" "$out/card.ps2"; cd "$here"
expand() { while IFS= read -r l || [ -n "$l" ]; do case "$l" in "include "*) f="config/ps2-input/flow/${l#include }$sfx.flow"; [ -f "$f" ] || f="config/ps2-input/flow/${l#include }.flow"; expand "$f" ;; *) printf '%s\n' "$l" ;; esac; done <"$1"; }
expand "$flow" | sed "s#^\(screenshot \)OUT/#\1$out/#" >"$out/$name.flow"
sink="$(pactl get-default-sink)"
echo "sink $sink" >"$out/levels.txt"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-wayland}" DISPLAY="${DISPLAY:-:0}"
nice -n 19 ionice -c3 "$run" "$exe" --iso "$iso" --memcard "$out/card.ps2" --gs gl --control "$out/$name.flow" --log-times --speed "${extra[@]}" >"$out/out.txt" 2>"$out/err.txt" &
game=$!
parec -d "$sink.monitor" --file-format=wav --format=s16le --rate=48000 --channels=2 "$out/sink.wav" &
rec=$!
trap 'kill $game $rec 2>/dev/null || true' EXIT
# spectacle -a captures the active window, and another program's window may have taken the focus since the game's own opened: before each capture KWin (the
# desktop's own scripting interface) is asked to make the window whose title begins "game - " the active one. FOCUS=0 leaves the focus alone.
cat >"$out/focus.js" <<'JS'
for (const w of workspace.windowList()) if (w.caption.indexOf("game - ") === 0) workspace.activeWindow = w;
JS
focus_game() {
  [ "${FOCUS:-1}" = 0 ] && return 0
  local id; id=$(gdbus call --session --dest org.kde.KWin --object-path /Scripting --method org.kde.kwin.Scripting.loadScript "$out/focus.js" ps2window 2>/dev/null | tr -dc 0-9) || return 0
  [ -n "$id" ] && gdbus call --session --dest org.kde.KWin --object-path "/Scripting/Script$id" --method org.kde.kwin.Script.run >/dev/null 2>&1
  gdbus call --session --dest org.kde.KWin --object-path /Scripting --method org.kde.kwin.Scripting.unloadScript ps2window >/dev/null 2>&1 || true
  sleep 1
}
t0=$SECONDS n=0
while kill -0 $game 2>/dev/null && [ $((SECONDS - t0)) -lt "$secs" ]; do
  sleep "$interval"
  n=$((n + 1))
  focus_game
  if [ -n "${CAPTURE:-}" ]; then $CAPTURE "$out/window-$n.png" || true; else spectacle -b -n -a -o "$out/window-$n.png" || true; fi
done
kill $game 2>/dev/null || true
wait $game 2>/dev/null || true
kill $rec 2>/dev/null || true
wait $rec 2>/dev/null || true
# wav-check (ps2recomp scripts/wav-check.py, WAV 48 kHz s16 stereo; WAV_CHECK is its path, or PS2RECOMP the checkout): length, level per second, silence, clipping, dominant frequency
wavcheck="${WAV_CHECK:-${PS2RECOMP:?set PS2RECOMP (a ps2recomp checkout) or WAV_CHECK}/scripts/wav-check.py}"
python3 "$wavcheck" "$out/sink.wav" --min-rms 8 >>"$out/levels.txt" || echo "wav-check failed (silent or unreadable): $sink.monitor" >>"$out/levels.txt"
tail -3 "$out/levels.txt"
