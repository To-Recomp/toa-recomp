#!/usr/bin/env python3
"""Speed of PS2 runs per area: the `[speed]` lines of `game_run --speed` cut by guest time into areas.

A line looks like

    [speed] guest 144.4 s: 111.7 fps, 1.86x real time, 0.0 pictures shown per second; CPU per guest second: ps2-ee 0.14, ps2-gs 0.13, ps2-vu1 0.45

and one run (a log file) gives, per area `NAME:FROM:TO` (guest seconds), the mean and the minimum of the real-time factor and the mean CPU seconds
per guest second of each machine thread. Several logs give several runs of the same areas, side by side; `--load` names the load average the host
had for each (`uptime` before the run) so that a number is read with the load it was measured under. Output is a Markdown table.

    tools/ps2_speed_table.py --area town:200:490 --area field:2750:3000 --load 3.1 run1/err.txt --load 4.0 run2/err.txt
"""
import argparse
import re
import sys

LINE = re.compile(r"^\[speed\] guest (\d+(?:\.\d+)?) s: [\d.]+ fps, (\d+(?:\.\d+)?)x real time.*?CPU per guest second: (.*)$")
THREAD = re.compile(r"(ps2-[a-z0-9]+(?:-row)?) (\d+(?:\.\d+)?)")
THREADS = ("ps2-ee", "ps2-gs", "ps2-vu1")


def parse(text):
    """[(guest seconds, x real time, {thread: cpu seconds per guest second})] in log order."""
    out = []
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            out.append((float(m.group(1)), float(m.group(2)), {k: float(v) for k, v in THREAD.findall(m.group(3))}))
    return out


def area(samples, lo, hi):
    """Mean and minimum speed and the mean CPU per thread of the samples with lo <= guest time < hi; None when there are none."""
    pick = [s for s in samples if lo <= s[0] < hi]
    if not pick:
        return None
    cpu = {t: sum(s[2].get(t, 0.0) for s in pick) / len(pick) for t in THREADS}
    return {"n": len(pick), "mean": sum(s[1] for s in pick) / len(pick), "min": min(s[1] for s in pick), "cpu": cpu}


def table(runs, areas):
    """Markdown: a row per area and run. runs = [(label, load, samples)], areas = [(name, lo, hi)]."""
    rows = ["| Area (guest s) | Run | Load | Samples | x real time (mean, min) | CPU s per guest s: ee / gs / vu1 |", "| --- | --- | --- | --- | --- | --- |"]
    for name, lo, hi in areas:
        for label, load, samples in runs:
            a = area(samples, lo, hi)
            if a is None:
                rows.append(f"| {name} ({lo:g}-{hi:g}) | {label} | {load} | 0 | not reached | |")
            else:
                c = a["cpu"]
                rows.append(f"| {name} ({lo:g}-{hi:g}) | {label} | {load} | {a['n']} | {a['mean']:.2f} ({a['min']:.2f}) | {c['ps2-ee']:.2f} / {c['ps2-gs']:.2f} / {c['ps2-vu1']:.2f} |")
    return "\n".join(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--area", action="append", required=True, metavar="NAME:FROM:TO", help="an area, guest seconds (repeatable)")
    ap.add_argument("--load", action="append", default=[], help="load average of the host for the next log (repeat before each log)")
    ap.add_argument("logs", nargs="+")
    args = ap.parse_args(argv)
    areas = []
    for a in args.area:
        name, lo, hi = a.rsplit(":", 2)
        areas.append((name, float(lo), float(hi)))
    runs = []
    for i, path in enumerate(args.logs):
        with open(path, errors="replace") as f:
            runs.append((f"run {i + 1}", args.load[i] if i < len(args.load) else "?", parse(f.read())))
    print(table(runs, areas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
