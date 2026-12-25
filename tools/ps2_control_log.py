#!/usr/bin/env python3
"""Turns the log of a hand-driven PS2 run into an input script (config/ps2-input format).

A run started with `game_run ... --control FIFO` prints a line for every `press`/`gpress` command:

    control: cross held from 412.660 s to 412.960 s of the program's time

(`stick` events have no control command: drive them with press of the d-pad). This tool reads such a log (a file or standard input) and writes
`press BUTTON AT DURATION` lines, in the order of the log, with an optional `--shift SECONDS` added to every start (the scripts of a later
segment are written from the process start, so a log of a run that was resumed from a pause needs no shift). Lines that are not control lines
are ignored, so the whole stderr of the runner can be piped in.

    tools/ps2_control_log.py run.log --header "Tales of the Abyss PS2 (undub): ..." > config/ps2-input/to-guy-scene-undub.txt
"""
import argparse
import re
import sys

LINE = re.compile(r"^control: (\w+) held from (\d+(?:\.\d+)?) s to (\d+(?:\.\d+)?) s of the program's time")


def convert(text, shift=0.0, start=None, end=None):
    out = []
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        at, until = float(m.group(2)), float(m.group(3))
        if (start is not None and at < start) or (end is not None and at >= end):
            continue
        out.append(f"press {m.group(1)} {at + shift:.3f} {max(until - at, 0.001):.3f}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("log", nargs="?", default="-", help="the runner's log (default: standard input)")
    ap.add_argument("--shift", type=float, default=0.0, help="seconds added to every start")
    ap.add_argument("--from", dest="start", type=float, help="keep only presses that start at or after this program time")
    ap.add_argument("--to", dest="end", type=float, help="keep only presses that start before this program time")
    ap.add_argument("--header", action="append", default=[], help="a comment line to put first (repeatable)")
    args = ap.parse_args(argv)
    text = sys.stdin.read() if args.log == "-" else open(args.log, encoding="utf-8", errors="replace").read()
    lines = convert(text, args.shift, args.start, args.end)
    if not lines:
        print("no control lines in the log", file=sys.stderr)
        return 1
    for h in args.header:
        print("# " + h)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
