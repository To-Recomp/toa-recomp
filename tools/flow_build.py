#!/usr/bin/env python3
"""Cut a frame script into a *flow* for `3ds-run --control`: a control file that waits for the title's milestones, then plays the part of the
script that belongs to each.

    flow_build.py SCRIPT WATCH_LOG OUT_DIR NAME [--word '*0x4f5578+0x3dc'] [--min-frames 150] [--timeout 9000] [--loop MAP:FILE:FRAMES]
    flow_build.py --ps2 SCRIPT RUN_LOG OUT_DIR NAME [--place REGEX] [--wait TEMPLATE] [--min-seconds 5] [--timeout 300] [--loop MAP:FILE:SECONDS]

SCRIPT is a reference script in frames (`config/3ds-input/*.txt`, played from the start of the process by `--script`) and WATCH_LOG the log of the
same run with `watch WORD` in its control file (lines `watch *0x4f5578+0x3dc: 0x00000062 at frame 6645`): the word is the map index of the game, so
a value that held for at least `--min-frames` frames is a place the run stood in. OUT_DIR gets `NAME.flow` and one `NAME-NN.txt` per place; the
part of SCRIPT that starts while the run is in a place is that place's file, its times counted from the frame the place was entered. The flow
is `waitmem WORD VALUE TIMEOUT quit` (wait for the place, TIMEOUT: twice the frames the reference spent in the place before, at least `--timeout`; end the run with status 4 when it does not come) followed by `play FILE`, so a replay
that is slower or faster than the reference (a load, a battle that takes more frames) starts every part at the right moment, where the plain
script drifts. `play` paths are written as OUT_DIR is given: run `3ds-run` from the directory they are relative to.

`--ps2` does the same for a PS2 title (`game_run --control FILE.flow`): a place is a map the game logs by name (`--place`, a regular expression whose
group 1 is the name, searched in the lines `[ee @ SECONDS] TEXT` that a run with `--log-times` prints; a map that was left again before `--min-seconds`
is ignored), SCRIPT is in seconds or frames (`config/ps2-input`), every part is written in seconds, and the flow's wait is `waitlog REGEX TIMEOUT quit`
with REGEX made from `--wait` (`{}` = the escaped name; no spaces, the control file splits at them) and TIMEOUT in seconds of the program's time.
"""
from __future__ import annotations

import argparse
import bisect
import math
import re
import struct
import sys
from pathlib import Path

FPS = 59.94
WATCH = re.compile(r"watch \S+: (?:first )?(0x[0-9a-fA-F]+) at frame (\d+)")
LINE_AT = {"press": 2, "stick": 3, "rstick": 3, "touch": 3}


def places(log: str, min_frames: int) -> list[tuple[int, int]]:
    """(value, frame entered) of every value that held for at least min_frames frames; value 0 (no map yet, or a flicker while one loads) is ignored."""
    changes: list[tuple[int, int]] = []
    for m in WATCH.finditer(log):
        value, frame = int(m.group(1), 16), int(m.group(2))
        if value and (not changes or changes[-1][0] != value):
            changes.append((value, frame))
    long = [c for i, c in enumerate(changes) if i + 1 == len(changes) or changes[i + 1][1] - c[1] >= min_frames]
    return [c for i, c in enumerate(long) if i == 0 or long[i - 1][0] != c[0]]  # a short visit in between leaves the same place twice in a row


class Frames:
    """Times of a 3DS script: whole frames, `120f`."""

    @staticmethod
    def parse(word: str) -> int:
        if not word.endswith("f"):
            raise ValueError(f"not a time in frames: {word}")
        return int(word[:-1])

    @staticmethod
    def fmt(t: int) -> str:
        return f"{t}f"


class Millis:
    """Times of a PS2 script, seconds (`12.5`) or frames (`300f`, 1/59.94 s), held as whole milliseconds and written as seconds."""

    @staticmethod
    def parse(word: str) -> int:
        try:
            return round(int(word[:-1]) * 1000 / FPS) if word.endswith("f") else round(float(word) * 1000)
        except ValueError:
            raise ValueError(f"not a time: {word}") from None

    @staticmethod
    def fmt(t: int) -> str:
        return f"{t / 1000:.3f}"


def frames(word: str) -> int:
    return Frames.parse(word)


def events(script: str, unit=Frames) -> list[tuple[str, list[str], int, int, int, int]]:
    """(command, leading words, start, duration, period, last start) per line; period 0 without `every`."""
    out = []
    for no, raw in enumerate(script.splitlines(), 1):
        w = raw.split("#")[0].split()
        if not w:
            continue
        at = LINE_AT.get(w[0])
        if at is None or len(w) < at + 2:
            raise ValueError(f"line {no}: not a script line")
        start, dur = unit.parse(w[at]), unit.parse(w[at + 1])
        period, until = 0, start
        if len(w) > at + 2:
            if len(w) != at + 6 or w[at + 2] != "every" or w[at + 4] != "until":
                raise ValueError(f"line {no}: bad 'every PERIOD until END'")
            period, until = unit.parse(w[at + 3]), unit.parse(w[at + 5])
        out.append((w[0], w[1:at], start, dur, period, until))
    return out


def split(script: str, cuts: list[int], unit=Frames) -> list[list[str]]:
    """The lines of every part: part k holds the events that start in [cuts[k], cuts[k+1]), counted from cuts[k]; events before cuts[0] are dropped."""
    parts: list[list[str]] = [[] for _ in cuts]
    bounds = cuts + [1 << 62]
    for cmd, head, start, dur, period, until in events(script, unit):
        starts = [start] if not period else list(range(start, until + 1, period))
        for k in range(len(cuts)):
            mine = [t for t in starts if bounds[k] <= t < bounds[k + 1]]
            if not mine:
                continue
            rel = [t - cuts[k] for t in mine]
            line = " ".join([cmd, *head, unit.fmt(rel[0]), unit.fmt(dur)])
            if len(mine) > 1:
                line += f" every {unit.fmt(period)} until {unit.fmt(rel[-1])}"
            parts[k].append(line)
    return parts


def shift(script: str, delta: int, unit=Frames) -> list[str]:
    """The lines of a script moved `delta` later."""
    out = []
    for cmd, head, start, dur, period, until in events(script, unit):
        line = " ".join([cmd, *head, unit.fmt(start + delta), unit.fmt(dur)])
        out.append(line + (f" every {unit.fmt(period)} until {unit.fmt(until + delta)}" if period else ""))
    return out


def part_end(lines: list[str], unit=Frames) -> int:
    """The time at which the last input of a part's lines ends (0 for none)."""
    return max((max(start, until) + dur for _, _, start, dur, _, until in events("\n".join(lines), unit)), default=0)


def compose(script: str, spots: list, out_dir: str, name: str, unit, timeout: int, loops: dict, header: list[str], wait) -> dict[str, str]:
    """The files of a flow over `spots` (value, time the reference entered it). `loops` maps a place to (loop script, span): after the recorded inputs of that
    place (a battle, whose length is not the reference's) the loop script is played, for at most that span, until the next place comes; the flow then drops
    what is left (`clear`) and waits for the next place that long. `wait(value, allowed)` is the flow's line that waits for a place."""
    parts = split(script, [t for _, t in spots], unit)
    while len(spots) > 1 and not parts[-1]:  # places after the end of the script (the reference went on) have nothing to play
        spots.pop(), parts.pop()
    for k, (value, _) in enumerate(spots):
        if value in loops:
            body, span = loops[value]
            parts[k] += shift(body, part_end(parts[k], unit) + unit.parse("60f"), unit)
    files: dict[str, str] = {}
    flow = list(header)
    for k, ((value, at), lines) in enumerate(zip(spots, parts)):
        fname = f"{name}-{k:02d}.txt"
        files[fname] = f"# {name}, place {value} (entered at {unit.fmt(at)} of the reference run); times from entering it\n" + "\n".join(lines) + ("\n" if lines else "")
        # the time allowed to reach a place: the reference took `at - previous` from the place before; twice that, and at least `timeout`
        allowed = max(timeout, 2 * (at - spots[k - 1][1])) if k else timeout
        if k and spots[k - 1][0] in loops:
            allowed = max(allowed, loops[spots[k - 1][0]][1])
        flow.append(wait(value, allowed))
        if k and spots[k - 1][0] in loops:
            flow.append("clear")
        if lines:
            flow.append(f"play {out_dir.rstrip('/')}/{fname}")
    files[f"{name}.flow"] = "\n".join(flow) + "\n"
    return files


def build(script: str, log: str, out_dir: str, name: str, word: str, min_frames: int, timeout: int, loops: dict[int, tuple[str, int]] | None = None) -> dict[str, str]:
    """The files to write, by name, for a 3DS flow (see the module text)."""
    spots = places(log, min_frames)
    if not spots:
        raise ValueError("the watch log holds no place that lasted long enough")
    header = [
        f"# Flow of {name}: waits for each place of the reference run (map index, `watch {word}`), then plays the part of the script that belongs to it.",
        f"# 3ds-run ... --control {name}.flow (from the directory the play paths are relative to); a place that does not come in time ends the run with status 4.",
        f"watch {word}",
    ]
    return compose(script, spots, out_dir, name, Frames, timeout, loops or {}, header, lambda value, allowed: f"waitmem {word} {value:#x} {allowed}f quit")


LOG_LINE = re.compile(r"\[ee @ (\d+(?:\.\d+)?)\] (.*)")


def places_ps2(log: str, place: str, min_ms: int) -> list[tuple[str, int]]:
    """(name, millisecond entered) of every map the log names (`[ee @ SECONDS] TEXT` lines, `place` = regex whose group 1 is the name) that was not left again
    within min_ms; a name twice in a row counts once."""
    rx = re.compile(place)
    seen: list[tuple[str, int]] = []
    for m in LOG_LINE.finditer(log):
        hit = rx.search(m.group(2))
        if hit:
            seen.append((hit.group(1), Millis.parse(m.group(1))))
    long = [c for i, c in enumerate(seen) if i + 1 == len(seen) or seen[i + 1][1] - c[1] >= min_ms]
    return [c for i, c in enumerate(long) if i == 0 or long[i - 1][0] != c[0]]


def build_ps2(script: str, log: str, out_dir: str, name: str, place: str, wait_template: str, min_seconds: float, timeout: float, loops: dict[str, tuple[str, int]] | None = None) -> dict[str, str]:
    """The files to write, by name, for a PS2 flow (see the module text); `timeout` and the spans of `loops` are in seconds."""
    spots = places_ps2(log, place, round(min_seconds * 1000))
    if not spots:
        raise ValueError("the log holds no place that lasted long enough (run with --log-times)")
    header = [
        f"# Flow of {name}: waits for each map of the reference run (the game's own log line), then plays the part of the script that belongs to it.",
        f"# game_run ... --control {name}.flow (from the directory the play paths are relative to); a map that does not come in time ends the run with status 4.",
    ]
    wait = lambda value, allowed: f"waitlog {wait_template.replace('{}', re.escape(value))} {Millis.fmt(allowed)} quit"  # noqa: E731
    return compose(script, spots, out_dir, name, Millis, round(timeout * 1000), loops or {}, header, wait)


def series(log: str, word: str) -> list[tuple[int, int]]:
    """(frame, value) of every change of `word` in a watch log."""
    pat = re.compile(r"watch " + re.escape(word) + r": (?:first )?(0x[0-9a-fA-F]+) at frame (\d+)")
    return [(int(m.group(2)), int(m.group(1), 16)) for m in pat.finditer(log)]


def as_float(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def route(log: str, word: str, place: int, xw: str, zw: str, modew: str, field: int, menuw: str, step: float, skip: int = 300, jump: float = 400.0, visit: int = -1, overshoot: float = 0.0) -> list[tuple[float, float]]:
    """The way a run walked through one visit of a place (map index `place`, the `visit`th, the last by default), as waypoints about `step` units apart.
    Positions are the float words xw and zw (a field object's x and z); only moments with the mode word `modew` at `field` and the menu word `menuw` at 0
    count (a battle or a menu leaves the position as it was or shows another object's), the first `skip` frames of the visit are ignored (the pointer to the
    object is stale then) and a jump of more than `jump` units between two changes ends a stretch (a scene, a battle's return): its few points stay out unless
    the stretch has at least ten different positions. The last position of the visit is always a waypoint, and with `overshoot` one more follows, that many units on along the
    heading of the last 100 units (the run left the place at that position while walking: a walk that stops short of the exit's edge never leaves)."""
    maps = series(log, word)
    spans = [(f, maps[i + 1][0] if i + 1 < len(maps) else 1 << 60) for i, (f, v) in enumerate(maps) if v == place and (i == 0 or maps[i - 1][1] != place)]
    if not spans:
        raise ValueError(f"place {place:#x} not in the log")
    t0, t1 = spans[visit]
    xs, zs, modes, menus = (series(log, w) for w in (xw, zw, modew, menuw))

    def at(seq: list[tuple[int, int]], t: int) -> int:
        i = bisect.bisect_right([f for f, _ in seq], t) - 1
        return seq[i][1] if i >= 0 else 0

    moments = sorted({f for f, _ in xs + zs if t0 + skip <= f < t1})
    stretches: list[list[tuple[float, float]]] = [[]]
    for f in moments:
        if at(modes, f) != field or at(menus, f) != 0:
            continue
        p = (as_float(at(xs, f)), as_float(at(zs, f)))
        cur = stretches[-1]
        if cur and math.dist(cur[-1], p) > jump:
            stretches.append([])
            cur = stretches[-1]
        cur.append(p)
    kept = [st for st in stretches if len(st) >= 10 and len({(round(x), round(z)) for x, z in st}) >= 10]  # a flicker between two values is not a walk
    points = [p for st in kept for p in st]
    out: list[tuple[float, float]] = []
    for p in points:
        if not out or math.dist(out[-1], p) >= step:
            out.append(p)
    if points and out[-1] != points[-1]:
        out.append(points[-1])
    if points and overshoot:
        last = points[-1]
        back = next((p for p in reversed(points) if math.dist(p, last) >= 100), None)
        if back:
            d = math.dist(back, last)
            out.append((last[0] + (last[0] - back[0]) / d * overshoot, last[1] + (last[1] - back[1]) / d * overshoot))
    return out


def steer_lines(points: list[tuple[float, float]], xref: str, zref: str, radius: float, timeout: int, pad: str, final_radius: float | None = None) -> list[str]:
    """One `steer` line per waypoint (the last with `final_radius`)."""
    return [f"steer {xref} {zref} {x:.0f} {z:.0f} {final_radius if (final_radius is not None and i + 1 == len(points)) else radius:g} {timeout}f {pad}" for i, (x, z) in enumerate(points)]


def main_route(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="flow_build.py route", description="steer lines for the way a reference run walked through a place")
    p.add_argument("watch_log"), p.add_argument("place", type=lambda s: int(s, 0))
    p.add_argument("--word", default="*0x4f5578+0x3dc"), p.add_argument("--x", default="*0x4fcf7c+0xd8"), p.add_argument("--z", default="*0x4fcf7c+0xe0")
    p.add_argument("--mode", default="0x50b3dc"), p.add_argument("--field", type=lambda s: int(s, 0), default=3), p.add_argument("--menu", default="0x4d0a1c")
    p.add_argument("--step", type=float, default=250), p.add_argument("--radius", type=float, default=80), p.add_argument("--timeout", type=int, default=1500)
    p.add_argument("--pad", default="1 0 0 -1", help="the camera matrix M0 M1 M2 M3 of the steer command"), p.add_argument("--visit", type=int, default=-1), p.add_argument("--overshoot", type=float, default=0, help="a last waypoint this far beyond the run's last position, along its heading")
    a = p.parse_args(argv)
    pts = route(Path(a.watch_log).read_text("utf-8", errors="replace"), a.word, a.place, a.x, a.z, a.mode, a.field, a.menu, a.step, visit=a.visit, overshoot=a.overshoot)
    print("\n".join(steer_lines(pts, a.x, a.z, a.radius, a.timeout, a.pad)))
    return 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "route":
        return main_route(argv[1:])
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ps2", action="store_true", help="a PS2 flow: times in seconds, places named by the game's log lines")
    p.add_argument("script"), p.add_argument("watch_log"), p.add_argument("out_dir"), p.add_argument("name")
    p.add_argument("--word", default="*0x4f5578+0x3dc"), p.add_argument("--min-frames", type=int, default=150), p.add_argument("--timeout", type=float, default=None)
    p.add_argument("--place", default=r"setup mapfile name -+> \[map/(\w+)\.pkb\]"), p.add_argument("--wait", default=r"map/{}\.pkb"), p.add_argument("--min-seconds", type=float, default=5)
    p.add_argument("--loop", action="append", default=[], metavar="MAP:FILE:SPAN", help="after the recorded inputs of place MAP play the script FILE, for at most SPAN (frames; seconds with --ps2)")
    a = p.parse_args(argv)
    loops: dict = {}
    for spec in a.loop:
        value, path, span = spec.split(":")
        loops[value if a.ps2 else int(value, 0)] = (Path(path).read_text("utf-8"), round(float(span) * 1000) if a.ps2 else int(span))
    text, log = Path(a.script).read_text("utf-8"), Path(a.watch_log).read_text("utf-8", errors="replace")
    if a.ps2:
        files = build_ps2(text, log, a.out_dir, a.name, a.place, a.wait, a.min_seconds, 300 if a.timeout is None else a.timeout, loops)
    else:
        files = build(text, log, a.out_dir, a.name, a.word, a.min_frames, 9000 if a.timeout is None else int(a.timeout), loops)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for fname, body in files.items():
        (out / fname).write_text(body, "utf-8")
    print(f"{len(files) - 1} parts in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
