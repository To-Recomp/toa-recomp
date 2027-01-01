#!/usr/bin/env python3
"""Writes the flow that loads save slot N from the title of a PS2 Tales of the Abyss (`game_run --control NAME.flow --log-times`).

    tools/ps2_continue.py N OUT_DIR [--jp] [--name continue-slotN]

The Load list opens with its cursor on the slot saved last, not on slot 1 (seen on a card with two saves: `continue-slot2.txt`, tuned on a card whose last
save was slot 1, pressed `down` on a card whose last save was slot 2 and loaded nothing). So the flow does not count from where the cursor happens to be: it
presses `up` more times than the list has rows on screen (the cursor stops at slot 1, it does not wrap) and then `down` N-1 times. The waits follow the
game's own log where it has a line for the moment: START skips the opening movie (60 s of the program's time), the title map is logged (`map/title.pkb`)
and its menu is up 36 s later, Continue is confirmed, the game logs the title being left (`BinManager`), the list takes 4 s to appear and read the card, the
dialog "Load selected game file?" is up 7 s after the slot is confirmed (its cursor starts on No: `up`, confirm), the load takes 24 s, then a confirm on
"Load complete!"; the flow ends when the game logs the map of the save (or `Field init` for a save made on the world map). The 36, 4, 7 and 24 s are the program's own clock, which does not depend on the
host's speed. Confirm is cross (US, undub) or circle (`--jp`). The flow writes OUT/NAME.flow and OUT/NAME-0K.txt parts; its `play` paths are written as OUT_DIR is
given (run from the directory they are relative to).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROWS = 7  # presses of `up` that surely reach slot 1 (the list shows 6 rows; the cursor stops at the top)
GAP = 0.5  # seconds between two presses of the list


def build(slot: int, out_dir: str, name: str, jp: bool = False) -> dict[str, str]:
    """The files by name: `NAME.flow` and its parts."""
    if slot < 1:
        raise ValueError("slots count from 1")
    ok = "circle" if jp else "cross"
    ups = f"press up 0 0.12 every {GAP:g} until {GAP * (ROWS - 1):g}"
    first_down = GAP * ROWS + 0.5
    downs = [f"press down {first_down:g} 0.12 every {GAP:g} until {first_down + GAP * (slot - 2):g}"] if slot > 1 else []
    pick = f"press {ok} {first_down + GAP * (slot - 1) + 0.3:g} 0.2"
    parts = {
        f"{name}-01.txt": ["press start 60 0.3"],
        f"{name}-02.txt": [f"press {ok} 0 0.67"],
        f"{name}-03.txt": [ups, *downs, pick],
        f"{name}-04.txt": ["press up 0 0.12", f"press {ok} 1.7 0.2"],
        f"{name}-05.txt": [f"press {ok} 0 0.2"],
    }
    files = {f: f"# {name}: slot {slot} from the title ({ok} confirms); times from the moment the flow starts the part\n" + "\n".join(lines) + "\n" for f, lines in parts.items()}
    where = out_dir.rstrip("/")
    flow = [
        f"# Flow `{name}`: loads save slot {slot} from the title screen (tools/ps2_continue.py; game_run ... --control {name}.flow --log-times, from the repository root).",
        f"play {where}/{name}-01.txt",
        r"waitlog map/title\.pkb 120 quit",
        "wait 36",
        f"play {where}/{name}-02.txt",
        "waitlog BinManager 30 quit",
        "wait 4",
        f"play {where}/{name}-03.txt",
        f"wait {first_down + GAP * (slot - 1) + 7.3:g}",
        f"play {where}/{name}-04.txt",
        "wait 24",
        f"play {where}/{name}-05.txt",
        r"waitlog setup\smapfile|Field\sinit 60 quit",
    ]
    files[f"{name}.flow"] = "\n".join(flow) + "\n"
    return files


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("slot", type=int), p.add_argument("out_dir")
    p.add_argument("--jp", action="store_true"), p.add_argument("--name")
    a = p.parse_args(argv)
    files = build(a.slot, a.out_dir, a.name or f"continue-slot{a.slot}" + ("-jp" if a.jp else ""), a.jp)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for fname, text in files.items():
        (out / fname).write_text(text, "utf-8")
    print(f"{len(files)} files in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
