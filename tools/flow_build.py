#!/usr/bin/env python3
"""Cut a frame script into a *flow* for `3ds-run --control`: a control file that waits for the title's milestones, then plays the part of the
script that belongs to each.

    flow_build.py SCRIPT WATCH_LOG OUT_DIR NAME [--word '*0x4f5578+0x3dc'] [--min-frames 150] [--timeout 9000] [--loop MAP:FILE:FRAMES]

SCRIPT is a reference script in frames (`config/3ds-input/*.txt`, played from the start of the process by `--script`) and WATCH_LOG the log of the
same run with `watch WORD` in its control file (lines `watch *0x4f5578+0x3dc: 0x00000062 at frame 6645`): the word is the map index of the game, so
a value that held for at least `--min-frames` frames is a place the run stood in. OUT_DIR gets `NAME.flow` and one `NAME-NN.txt` per place; the
part of SCRIPT that starts while the run is in a place is that place's file, its times counted from the frame the place was entered. The flow
is `waitmem WORD VALUE TIMEOUT quit` (wait for the place, TIMEOUT: twice the frames the reference spent in the place before, at least `--timeout`; end the run with status 4 when it does not come) followed by `play FILE`, so a replay
that is slower or faster than the reference (a load, a battle that takes more frames) starts every part at the right moment, where the plain
script drifts. `play` paths are written as OUT_DIR is given: run `3ds-run` from the directory they are relative to.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

WATCH = re.compile(r"watch \S+: (?:first )?(0x[0-9a-fA-F]+) at frame (\d+)")
LINE_AT = {"press": 2, "stick": 3, "touch": 3}


def places(log: str, min_frames: int) -> list[tuple[int, int]]:
    """(value, frame entered) of every value that held for at least min_frames frames; value 0 (no map yet, or a flicker while one loads) is ignored."""
    changes: list[tuple[int, int]] = []
    for m in WATCH.finditer(log):
        value, frame = int(m.group(1), 16), int(m.group(2))
        if value and (not changes or changes[-1][0] != value):
            changes.append((value, frame))
    long = [c for i, c in enumerate(changes) if i + 1 == len(changes) or changes[i + 1][1] - c[1] >= min_frames]
    return [c for i, c in enumerate(long) if i == 0 or long[i - 1][0] != c[0]]  # a short visit in between leaves the same place twice in a row


def frames(word: str) -> int:
    if not word.endswith("f"):
        raise ValueError(f"not a time in frames: {word}")
    return int(word[:-1])


def events(script: str) -> list[tuple[str, list[str], int, int, int, int]]:
    """(command, leading words, start, duration, period, last start) per line; period 0 without `every`."""
    out = []
    for no, raw in enumerate(script.splitlines(), 1):
        w = raw.split("#")[0].split()
        if not w:
            continue
        at = LINE_AT.get(w[0])
        if at is None or len(w) < at + 2:
            raise ValueError(f"line {no}: not a script line")
        start, dur = frames(w[at]), frames(w[at + 1])
        period, until = 0, start
        if len(w) > at + 2:
            if len(w) != at + 6 or w[at + 2] != "every" or w[at + 4] != "until":
                raise ValueError(f"line {no}: bad 'every PERIOD until END'")
            period, until = frames(w[at + 3]), frames(w[at + 5])
        out.append((w[0], w[1:at], start, dur, period, until))
    return out


def split(script: str, cuts: list[int]) -> list[list[str]]:
    """The lines of every part: part k holds the events that start in [cuts[k], cuts[k+1]), counted from cuts[k]; events before cuts[0] are dropped."""
    parts: list[list[str]] = [[] for _ in cuts]
    bounds = cuts + [1 << 62]
    for cmd, head, start, dur, period, until in events(script):
        starts = [start] if not period else list(range(start, until + 1, period))
        for k in range(len(cuts)):
            mine = [t for t in starts if bounds[k] <= t < bounds[k + 1]]
            if not mine:
                continue
            rel = [t - cuts[k] for t in mine]
            line = " ".join([cmd, *head, f"{rel[0]}f", f"{dur}f"])
            if len(mine) > 1:
                line += f" every {period}f until {rel[-1]}f"
            parts[k].append(line)
    return parts


def shift(script: str, delta: int) -> list[str]:
    """The lines of a frame script moved `delta` frames later."""
    out = []
    for cmd, head, start, dur, period, until in events(script):
        line = " ".join([cmd, *head, f"{start + delta}f", f"{dur}f"])
        out.append(line + (f" every {period}f until {until + delta}f" if period else ""))
    return out


def part_end(lines: list[str]) -> int:
    """The frame at which the last input of a part's lines ends (0 for none)."""
    return max((max(start, until) + dur for _, _, start, dur, _, until in events("\n".join(lines))), default=0)


def build(script: str, log: str, out_dir: str, name: str, word: str, min_frames: int, timeout: int, loops: dict[int, tuple[str, int]] | None = None) -> dict[str, str]:
    """The files to write, by name. `loops` maps a place (map index) to (loop script, frames): after the recorded inputs of that place (a battle, whose length
    is not the reference's) the loop script is played, for at most that many frames, until the next place comes; the flow then drops what is left (`clear`)
    and waits for the next place that long."""
    loops = loops or {}
    spots = places(log, min_frames)
    if not spots:
        raise ValueError("the watch log holds no place that lasted long enough")
    parts = split(script, [f for _, f in spots])
    while len(spots) > 1 and not parts[-1]:  # places after the end of the script (the reference went on) have nothing to play
        spots.pop(), parts.pop()
    for k, (value, _) in enumerate(spots):
        if value in loops:
            body, span = loops[value]
            parts[k] += shift(body, part_end(parts[k]) + 60)
    files: dict[str, str] = {}
    flow = [
        f"# Flow of {name}: waits for each place of the reference run (map index, `watch {word}`), then plays the part of the script that belongs to it.",
        f"# 3ds-run ... --control {name}.flow (from the directory the play paths are relative to); a place that does not come in time ends the run with status 4.",
        f"watch {word}",
    ]
    for k, ((value, frame), lines) in enumerate(zip(spots, parts)):
        fname = f"{name}-{k:02d}.txt"
        files[fname] = f"# {name}, place {value:#x} (entered at frame {frame} of the reference run); times in frames from entering it\n" + "\n".join(lines) + ("\n" if lines else "")
        # the time allowed to reach a place: the reference took `frame - previous` frames from the place before; twice that, and at least `timeout`
        allowed = max(timeout, 2 * (frame - spots[k - 1][1])) if k else timeout
        if k and spots[k - 1][0] in loops:
            allowed = max(allowed, loops[spots[k - 1][0]][1])
        flow.append(f"waitmem {word} {value:#x} {allowed}f quit")
        if k and spots[k - 1][0] in loops:
            flow.append("clear")
        if lines:
            flow.append(f"play {out_dir.rstrip('/')}/{fname}")
    files[f"{name}.flow"] = "\n".join(flow) + "\n"
    return files


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("script"), p.add_argument("watch_log"), p.add_argument("out_dir"), p.add_argument("name")
    p.add_argument("--word", default="*0x4f5578+0x3dc"), p.add_argument("--min-frames", type=int, default=150), p.add_argument("--timeout", type=int, default=9000)
    p.add_argument("--loop", action="append", default=[], metavar="MAP:FILE:FRAMES", help="after the recorded inputs of place MAP play the script FILE (frames), for at most FRAMES")
    a = p.parse_args(argv)
    loops = {}
    for spec in a.loop:
        value, path, span = spec.split(":")
        loops[int(value, 0)] = (Path(path).read_text("utf-8"), int(span))
    files = build(Path(a.script).read_text("utf-8"), Path(a.watch_log).read_text("utf-8", errors="replace"), a.out_dir, a.name, a.word, a.min_frames, a.timeout, loops)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for fname, text in files.items():
        (out / fname).write_text(text, "utf-8")
    print(f"{len(files) - 1} parts in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
