#!/usr/bin/env python3
"""One realtime run of a 3DS flow with automatic hang, crash and desync detection, a picture of every desync, and optional SIGSTOP stalls. The 3DS twin of
tools/ps2_soak.py (same verdicts, same verdict.txt row, same stall model; its parser and watchdog are the ones used here).

    tools/arm11_soak.py RELEASE FLOW CARD OUTDIR --build DIR [--window] [--stall-every S] [--stall-at S ...] [--hang-s S] [--max-wall S]
    tools/arm11_soak.py --table OUTDIR...

RELEASE is us, eu or jp (the flow parts' `jp-` copies are used for jp). FLOW is a name of FLOWS below: the `--script` that loads a save and the chain of
`config/3ds-input/flow/*.flow` parts that is `cat`ted into the one control file (a `--control` file's readers run in parallel). DIR is a prepared instance
(`toa-prepare IMAGE --data DIR`: DIR/bin/3ds-run and DIR/game/title.cxi). CARD is the save directory the run starts from (`hall` saves for the flows that
start at the title with slot 1, a directory a `engeve` run wrote for the ones that start from slot 2); it is copied to OUTDIR/saves, which the run writes to.

The run is realtime (`--speed` of 3ds-run left at 1) and always has the window code path, which `shot` needs: headless means SDL's `offscreen` driver and no
sound, `--window` the desktop (DISPLAY :0, SDL's Wayland driver unless SDL_VIDEODRIVER is set) with sound. `3ds-run --log-speed` prints the `[speed]` line once a second.
A hang is: no picture (GX display transfer) for `--hang-s` wall seconds or no `[speed]` line for 40 s: the process is dumped (`gdb` backtraces, a core)
and killed. A crash is an exit by a signal or a status other than 0 (done), 124 (`--timeout`) and 4 (the flow's `waitmem ... quit`, not used here).
A desync is a `waitmem` of the flow that timed out: the flow's `quit` is taken off its `waitmem` lines, so the run goes on to be photographed
(`desync-1.png`, from the window the game is drawn in) and then ended with `quit`; a flow that should have written the inn save (slot 2, `TOA_001`) and did not is one too.
Exit status 0 only for a clean run; the verdict line is OUTDIR/verdict.txt. Files: err.txt, flow.flow, side.ctl, stalls.txt, threads.txt and core.* of a hang.
Pictures and saves are game output: keep them out of git.
"""
import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ps2_soak as common  # noqa: E402  (parse_speed, Watch, stall_thread, dump_hung: one convention for both consoles)

REPO = Path(__file__).resolve().parents[1]
INPUT = REPO / "config" / "3ds-input"
FLOWS_DIR = INPUT / "flow"
# name: (the --script that loads the save, the flow parts in order, which card it starts from, writes the slot 2 save)
FLOWS = {
    "load-hall": ("continue", ["load-hall"], "hall", False),
    "load-slot2": ("continue-slot2", ["load-slot2"], "slot2", False),
    "to-engeve": ("continue", ["to-engeve"], "hall", False),
    "engeve": ("continue", ["to-engeve", "engeve-inn", "engeve-night"], "hall", True),
    "engeve-items": ("continue", ["to-engeve", "engeve-inn", "engeve-items"], "hall", True),
    "night": ("continue-slot2", ["engeve-night"], "slot2", False),
    "items": ("continue-slot2", ["engeve-items"], "slot2", False),
}
HANG_AFTER_TIMEOUT_S = 15
TIMEOUT = re.compile(r"control: waitmem TIMEOUT after (\d+) frames \(frame (\d+)\): (waitmem [^\n]*?) \(the word is")
SHOT = re.compile(r"window screenshot (\S+) \d+x\d+")
SLOT2 = Path("files") / "TOA_001" / "TOA_001"


def flow_text(parts, jp):
    """The control file: the parts one after the other (`jp-` copies for jp), the `quit` of every `waitmem` taken off, a final `quit`."""
    lines = []
    for p in parts:
        f = FLOWS_DIR / f"{'jp-' if jp else ''}{p}.flow"
        if not f.exists():
            raise SystemExit(f"no flow {f.name}")
        lines += f.read_text(encoding="utf-8").splitlines()
    out = [re.sub(r"^(waitmem .*\d+f) quit\s*$", r"\1", l) for l in lines]
    return "\n".join(out + ["quit"]) + "\n"


def desyncs(text):
    """[(frames waited, frame, the waitmem line)] of every flow wait that timed out."""
    return [(int(a), int(b), c) for a, b, c in TIMEOUT.findall(text)]


def classify(rc, speeds, text, wrote_slot2=True, wants_slot2=False):
    """(verdict, note) of a finished process. `speeds` are the parsed `[speed]` tuples, `text` the runner's log."""
    bad = desyncs(text)
    if rc not in (0, 4, 124):
        note = f"exit {rc}"
        m = re.findall(r"(3ds-run: (?:guest fault|err:f|unimplemented|execution|fatal)[^\n]*|stopped:[^\n]*)", text[-20000:])
        if m:
            note += " " + m[-1][:160]
        return "CRASH", note
    last = speeds[-HANG_AFTER_TIMEOUT_S:]
    if bad and last and len(last) == HANG_AFTER_TIMEOUT_S and all(s[2] == 0.0 for s in last):
        return "HANG", f"a waitmem timed out with no pictures for {HANG_AFTER_TIMEOUT_S} s: {bad[0][2]}"
    if bad:
        return "DESYNC", f"{len(bad)} waitmem timed out, first after {bad[0][0]} frames: {bad[0][2]}"
    if wants_slot2 and not wrote_slot2:
        return "DESYNC", "the flow ended and slot 2 (TOA_001) was not written"
    if rc == 124:
        return "OK", "ended by --timeout"
    return "OK", ""


def parse_row(line):
    """The verdict.txt row as a dict (tools/ps2_soak.py writes the same columns)."""
    c = line.rstrip("\n").split("\t")
    d = {"name": c[0], "release": c[1], "flow": c[2], "mode": c[3], "verdict": c[5], "note": c[-1] if len(c) > 10 else ""}
    for x in c[4:]:
        for key in ("stalls", "wall", "guest"):
            if x.startswith(key + "="):
                d[key] = float(x.split("=")[1])
    return d


def table(rows):
    """Markdown table per release: runs, guest minutes (window runs), stalled runs / stalls, hangs, crashes, desyncs. Rows are parse_row dicts."""
    out = ["| Release | Runs | Guest min (window) | Stalled runs / stalls | Hangs | Crashes | Desyncs |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for rel in sorted({r["release"] for r in rows}):
        rs = [r for r in rows if r["release"] == rel]
        g = sum(r.get("guest", 0) for r in rs) / 60
        gw = sum(r.get("guest", 0) for r in rs if r["mode"] == "window") / 60
        st = [r.get("stalls", 0) for r in rs]
        n = lambda v: sum(1 for r in rs if r["verdict"] == v)  # noqa: E731
        out.append(f"| {rel} | {len(rs)} | {g:.0f} ({gw:.0f}) | {sum(1 for s in st if s)} / {int(sum(st))} | {n('HANG')} | {n('CRASH')} | {n('DESYNC')} |")
    return "\n".join(out)


def read_rows(dirs):
    rows = []
    for d in dirs:
        for v in sorted(Path(d).glob("**/verdict.txt")):
            rows.append(parse_row(v.read_text()))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("release", nargs="?", choices=["us", "eu", "jp"])
    ap.add_argument("flow", nargs="?", choices=sorted(FLOWS))
    ap.add_argument("card", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--build", help="a prepared instance (DIR/bin/3ds-run, DIR/game/title.cxi)")
    ap.add_argument("--window", action="store_true")
    ap.add_argument("--stall-every", type=float, default=0, help="mean wall seconds between stalls (0: none)")
    ap.add_argument("--stall-at", type=float, action="append", default=[], help="a stall of 100 to 300 ms at this wall second")
    ap.add_argument("--hang-s", type=float, default=60)
    ap.add_argument("--max-wall", type=float, default=7200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--table", nargs="+", metavar="OUTDIR", help="print the table of the verdict.txt files below these directories and exit")
    ap.add_argument("extra", nargs="*", help="more 3ds-run options (after --)")
    a = ap.parse_args(argv)
    if a.table:
        print(table(read_rows(a.table)))
        return 0
    if not (a.release and a.flow and a.card and a.out and a.build):
        ap.error("RELEASE FLOW CARD OUTDIR --build are required")

    build = Path(a.build).resolve()
    script, parts, _, wants_slot2 = FLOWS[a.flow]
    out = Path(a.out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copytree(a.card, out / "saves")
    (out / "flow.flow").write_text(flow_text(parts, a.release == "jp"))
    (out / "side.ctl").write_text("")
    cmd = ["nice", "-n", "19", "ionice", "-c3", str(build / "bin" / "3ds-run"), str(build / "game" / "title.cxi"), "--lenient", "--save-dir", str(out / "saves"),
           "--window", "2", "--log-speed", "--script", str(INPUT / f"{script}.txt"), "--control", str(out / "flow.flow"), "--control", str(out / "side.ctl"),
           "--timeout", str(int(a.max_wall))]
    env = dict(os.environ)
    if a.window:
        env.setdefault("DISPLAY", ":0")
        env.setdefault("SDL_VIDEODRIVER", "wayland")
        env.setdefault("WAYLAND_DISPLAY", "wayland-1")
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    else:
        env["SDL_VIDEODRIVER"] = "offscreen"
        cmd.append("--mute")
    cmd += a.extra
    (out / "cmd.txt").write_text(" ".join(cmd) + "\n")
    t0 = time.time()
    with open(out / "err.txt", "wb") as errf, open(out / "out.txt", "wb") as outf:
        p = subprocess.Popen(cmd, stdout=outf, stderr=errf, env=env, cwd=REPO)
    stalls, stop, stall_until = [], threading.Event(), [0.0]
    if a.stall_every or a.stall_at:
        threading.Thread(target=common.stall_thread, args=(p, t0, a, random.Random(a.seed), stop, stalls, stall_until), daemon=True).start()

    watch, speeds, pos, verdict, note = common.Watch(), [], 0, None, ""
    errtxt, shot_asked, quit_sent = "", None, None
    while True:
        time.sleep(1)
        with open(out / "err.txt", "rb") as f:
            f.seek(pos)
            chunk = f.read()
            pos += len(chunk)
        text = chunk.decode("utf8", "replace")
        errtxt += text
        for l in text.splitlines():
            s = common.parse_speed(l)
            if s:
                speeds.append(s)
                watch.feed(s, time.time(), time.time() < stall_until[0])
        now = time.time()
        # the first flow wait that timed out: a picture of the window, then the run ends
        if shot_asked is None and desyncs(errtxt):
            shot_asked = (out / "desync-1.png", now)
            with open(out / "side.ctl", "a") as f:
                f.write(f"shot {shot_asked[0]}\n")
        elif shot_asked and quit_sent is None and (any(m == str(shot_asked[0]) for m in SHOT.findall(errtxt)) or now - shot_asked[1] > 20):
            with open(out / "side.ctl", "a") as f:
                f.write("quit\n")
            quit_sent = now
        rc = p.poll()
        if rc is not None:
            break
        if quit_sent and now - quit_sent > 30:
            verdict, note = "HANG", "did not end 30 s after quit"
        elif watch.hung(a.hang_s):
            verdict, note = "HANG", f"no new picture for {watch.zero} s at guest {watch.guest:.1f}"
        elif watch.silent(now, now < stall_until[0]):
            verdict, note = "HANG", f"no speed line for {common.NO_SPEED_S} s at guest {watch.guest:.1f}"
        elif now - t0 > a.max_wall + 60:
            verdict, note = "HANG", "past the max wall time"
        if verdict:
            break
    stop.set()
    errtxt = (out / "err.txt").read_bytes().decode("utf8", "replace")
    if verdict:
        note += common.dump_hung(p.pid, out)
        p.kill()
        p.wait()
    else:
        verdict, note = classify(rc, speeds, errtxt, wrote_slot2=(out / "saves" / SLOT2).exists(), wants_slot2=wants_slot2)
    if re.search(r"3ds-run: window: ", errtxt):
        note += " | NO WINDOW: " + re.search(r"3ds-run: window: [^\n]*", errtxt).group(0)[:100]
    audio = re.findall(r"3ds-run: audio: .*$", errtxt, re.M)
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
