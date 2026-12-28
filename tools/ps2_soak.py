#!/usr/bin/env python3
"""One realtime run of a PS2 flow with automatic hang and crash detection, and optional SIGSTOP stalls (a late host thread).

    tools/ps2_soak.py RELEASE FLOW CARD OUTDIR --build DIR --iso ISO [--window] [--stall-every S] [--stall-at S ...] [--hang-s S] [--diag]

RELEASE is us, jp or undub (the flow's `-jp` / `-undub` copy is used where there is one). FLOW is a name in config/ps2-input/flow, or a path to a
flow file. DIR is the scratch build (`scripts/ps2-scratch.sh`: DIR/build/gen/game_run, DIR/gen/EXE); a window needs SDL2 in that build
(`cmake -DSDL2_DIR=...`): without it the runner has no window and this tool reports it. CARD is copied to OUTDIR/card.ps2.

The run is realtime (the host's clock, not the virtual one), headless or in a window (SDL's default driver, `SDL_VIDEODRIVER` picks the Wayland one).
A hang is: no new picture for `--hang-s` wall seconds (the `[speed]` lines count the pictures the window showed, or, headless, the 60 Hz samples in
which the GS was written), or no `[speed]` line for 40 s. The process is then dumped (`gdb` thread backtraces and a core) and killed. A crash is an exit by a signal or
a status other than 0 (done), 3 (`--timeout`) and 4 (a `waitlog ... quit` of the flow did not match: a hang when the pictures had stopped, otherwise
a desync of the flow, the game still running). Stalls stop the process with SIGSTOP for 50 to 400 ms; the pictures are not counted during one.
Exit status 0 only for a clean run; the verdict line is OUTDIR/verdict.txt. Files: err.txt, out.txt, flow.flow, stalls.txt, threads.txt and core.* of a hang.
Pictures and recordings are game output: keep them out of git.
"""
import argparse
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FLOWS = REPO / "config" / "ps2-input" / "flow"
SFX = {"us": "", "jp": "-jp", "undub": "-undub"}
SPEED = re.compile(r"\[speed\] guest ([\d.]+) s: [\d.]+ fps, ([\d.]+)x real time, ([\d.]+) pictures shown")
NO_SPEED_S = 40


def parse_speed(line):
    """(guest seconds, real-time factor, pictures per second) of a `[speed]` line, or None."""
    m = SPEED.search(line)
    return (float(m.group(1)), float(m.group(2)), float(m.group(3))) if m else None


def expand_flow(name, sfx, out, flows=FLOWS):
    """The flow with its `include`s expanded and `OUT/` in `screenshot` lines replaced by `out`; ends in `quit` (the continue-* flows have none)."""
    def find(n):
        if os.path.exists(n):
            return Path(n)
        for p in (flows / f"{n}{sfx}.flow", flows / f"{n}.flow"):
            if p.exists():
                return p
        raise SystemExit(f"no flow {n}")

    lines = []

    def rec(path):
        for l in path.read_text(encoding="utf-8").splitlines():
            if l.startswith("include "):
                rec(find(l[len("include "):]))
            else:
                lines.append(re.sub(r"^(screenshot )OUT/", lambda m: m.group(1) + str(out) + "/", l))

    rec(find(name))
    if not lines or lines[-1].strip() != "quit":
        lines.append("quit")
    return "\n".join(lines) + "\n"


def diag_flow(text, out):
    """Every `waitlog ... quit` goes on when it does not match and is followed by a picture, so a desync can be looked at."""
    o = []
    for i, l in enumerate(text.splitlines()):
        if l.startswith("waitlog ") and l.endswith(" quit"):
            o += [l[:-5], f"screenshot {out}/diag-{i:03d}.png"]
        else:
            o.append(l)
    return "\n".join(o) + "\n"


class Watch:
    """Counts the seconds without a new picture. A stall (and the seconds after it) does not count."""

    def __init__(self):
        self.zero = 0
        self.guest = 0.0
        self.last_line = None  # wall time of the last speed line

    def feed(self, speed, wall, stalled=False):
        self.guest = speed[0]
        self.last_line = wall
        self.zero = self.zero + 1 if speed[2] == 0.0 and not stalled else 0

    def hung(self, hang_s):
        return self.zero >= hang_s

    def silent(self, wall, stalled=False):
        return not stalled and self.last_line is not None and wall - self.last_line > NO_SPEED_S


def classify(rc, speeds, text):
    """(verdict, note) of a finished process. `speeds` are the parsed `[speed]` tuples, `text` the runner's log."""
    bad = re.findall(r"control: waitlog (\S+): no match", text)
    if rc == 0:
        return ("DESYNC", "no match: " + ", ".join(bad)) if bad else ("OK", "")
    if rc == 3:
        return ("OK", "ended by --timeout")
    if rc == 4:
        last = speeds[-15:]
        if last and all(s[2] == 0.0 for s in last):
            return "HANG", "a waitlog timed out with no pictures for 15 s"
        m = re.findall(r"control: waitlog (\S+): (.*)", text)
        return "DESYNC", "; ".join(f"{x} {y}" for x, y in m[-1:])
    note = f"exit {rc}"
    m = re.findall(r"(stopped:.*|execution runs off.*|exception.*)", text[-20000:])
    if m:
        note += " " + m[-1][:160]
    return "CRASH", note


def dump_hung(pid, out):
    """Thread backtraces and a core of the hung process (it is left to the caller to kill)."""
    try:
        with open(out / "threads.txt", "w") as f:
            subprocess.run(["gdb", "-batch", "-p", str(pid), "-ex", "thread apply all bt 12"], stdout=f, stderr=subprocess.STDOUT, timeout=120)
        subprocess.run(["gcore", "-o", str(out / "core"), str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        return f" (dump failed: {e})"
    return ""


def stall_thread(p, t0, args, rng, stop, stalls, stall_until):
    sched = sorted(args.stall_at)
    nxt = (time.time() - t0) + rng.uniform(0.5, 1.5) * args.stall_every if args.stall_every else None
    while not stop.is_set() and p.poll() is None:
        now = time.time() - t0
        fire = None
        if sched and now >= sched[0]:
            fire = rng.uniform(100, 300)
            sched.pop(0)
        elif nxt is not None and now >= nxt:
            fire = rng.uniform(50, 400)
            nxt = now + rng.uniform(0.5, 1.5) * args.stall_every
        if fire:
            try:
                os.kill(p.pid, signal.SIGSTOP)
                stall_until[0] = time.time() + fire / 1000 + 4
                stop.wait(fire / 1000)
            finally:
                try:
                    os.kill(p.pid, signal.SIGCONT)
                except ProcessLookupError:
                    pass
            stalls.append((round(now, 1), int(fire)))
        stop.wait(0.05)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("release", choices=sorted(SFX))
    ap.add_argument("flow")
    ap.add_argument("card")
    ap.add_argument("out")
    ap.add_argument("--build", required=True, help="the scratch build directory (DIR/build/gen/game_run, DIR/gen/EXE)")
    ap.add_argument("--iso", required=True)
    ap.add_argument("--exe", help="the executable below DIR/gen (default: the only SLxS_nnn.nn there)")
    ap.add_argument("--window", action="store_true")
    ap.add_argument("--stall-every", type=float, default=0, help="mean wall seconds between stalls (0: none)")
    ap.add_argument("--stall-at", type=float, action="append", default=[], help="a stall of 100 to 300 ms at this wall second")
    ap.add_argument("--hang-s", type=float, default=60)
    ap.add_argument("--max-wall", type=float, default=7200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--diag", action="store_true", help="a waitlog that does not match does not end the run; a picture follows it")
    ap.add_argument("extra", nargs="*", help="more game_run options (after --)")
    a = ap.parse_args(argv)

    build = Path(a.build)
    exe = Path(a.exe) if a.exe else next(iter(sorted((build / "gen").glob("S[LC][PU]S_*.*"))), None)
    if not exe:
        raise SystemExit("no executable below DIR/gen")
    exe = exe if exe.is_absolute() else build / "gen" / exe
    out = Path(a.out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(a.card, out / "card.ps2")
    text = expand_flow(a.flow, SFX[a.release], out)
    if a.diag:
        text = diag_flow(text, out)
    (out / "flow.flow").write_text(text)
    cmd = ["nice", "-n", "19", "ionice", "-c3", str(build / "build" / "gen" / "game_run"), str(exe), "--iso", a.iso, "--memcard", str(out / "card.ps2"),
           "--gs", "gl", "--control", str(out / "flow.flow"), "--log-times", "--speed", "--realtime", "--timeout", str(int(a.max_wall))]
    if not a.window:
        cmd.append("--headless")
    cmd += a.extra
    env = dict(os.environ)
    if a.window:
        env.setdefault("DISPLAY", ":0")
    (out / "cmd.txt").write_text(" ".join(cmd) + "\n")
    t0 = time.time()
    with open(out / "err.txt", "wb") as errf, open(out / "out.txt", "wb") as outf:
        p = subprocess.Popen(cmd, stdout=outf, stderr=errf, env=env, cwd=REPO)
    stalls, stop, stall_until = [], threading.Event(), [0.0]
    if a.stall_every or a.stall_at:
        threading.Thread(target=stall_thread, args=(p, t0, a, random.Random(a.seed), stop, stalls, stall_until), daemon=True).start()

    watch, speeds, pos, verdict, note = Watch(), [], 0, None, ""
    while True:
        time.sleep(1)
        with open(out / "err.txt", "rb") as f:
            f.seek(pos)
            chunk = f.read()
            pos += len(chunk)
        for l in chunk.decode("utf8", "replace").splitlines():
            s = parse_speed(l)
            if s:
                speeds.append(s)
                watch.feed(s, time.time(), time.time() < stall_until[0])
        rc = p.poll()
        if rc is not None:
            break
        if watch.hung(a.hang_s):
            verdict, note = "HANG", f"no new picture for {watch.zero} s at guest {watch.guest:.1f}"
        elif watch.silent(time.time(), time.time() < stall_until[0]):
            verdict, note = "HANG", f"no speed line for {NO_SPEED_S} s at guest {watch.guest:.1f}"
        elif time.time() - t0 > a.max_wall + 60:
            verdict, note = "HANG", "past the max wall time"
        if verdict:
            break
    stop.set()
    errtxt = (out / "err.txt").read_bytes().decode("utf8", "replace")
    if verdict:
        note += dump_hung(p.pid, out)
        p.kill()
        p.wait()
    else:
        verdict, note = classify(rc, speeds, errtxt)
    if a.window and re.search(r"no (OpenGL )?window|running without one", errtxt):
        note += " | NO WINDOW (a build without SDL2?): " + re.search(r"no (OpenGL )?window[^\n]*", errtxt).group(0)[:100]
    audio = re.findall(r"audio: .*$", errtxt, re.M)
    if a.window and audio:
        note += " | " + audio[-1][:150]
    rts = [s[1] for s in speeds if s[0] > 20]
    row = [out.name, a.release, a.flow, "window" if a.window else "headless", f"stalls={len(stalls)}", verdict, f"wall={time.time() - t0:.0f}", f"guest={watch.guest:.0f}",
           f"rt_min={min(rts):.2f}" if rts else "rt_min=-", f"rt_avg={sum(rts) / len(rts):.2f}" if rts else "rt_avg=-", note]
    (out / "stalls.txt").write_text(repr(stalls))
    (out / "verdict.txt").write_text("\t".join(row) + "\n")
    print("\t".join(row))
    if verdict != "HANG":
        for c in out.glob("core*"):
            c.unlink()
    return 0 if verdict == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())
