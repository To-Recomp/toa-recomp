#!/usr/bin/env python3
"""Walks Luke through a PS2 field or dungeon by his position in memory, not by timed presses (the PS2 twin of the arm11 `gate`/`steer` control commands).

    tools/ps2_walk.py GAME_RUN EXE ISO CARD OUTDIR ROUTE... [--jp] [--load SLOT]

The runner is started with a FIFO `--control` and the program is held (`run`) between decisions, so the walk does not depend on the host's speed. Each
step reads Luke's position (the player actor, behind a static pointer of the executable) and the follow camera (eye and target, two static vectors): the
direction from eye to target is what "up" on the stick means. The camera itself stops at the edges of some maps, so it does not say where Luke is. The stick is pushed towards the next point of the route for a fraction of a second, and the position is
read again. On the world map (`field00`) his position is a static vector of its own, and the way "up" leads is learnt from the steps taken.
A Luke who does not move the way he was pushed is in a dialogue, a scene or a battle (the party fights on its own on Auto): the confirm
button is pressed (cross; circle with `--jp`) until he walks again, and after some confirms without effect he is taken to stand against something and
is steered sideways. A map is known by the game's own line `setup mapfile name -----> [map/NAME.pkb]`.

ROUTE is a text file (`config/ps2-input/walk/*.walk`; several are walked one after another in the same run), one step per line, `#` starts a comment:

    map NAME               the walk is (or has to be) in map NAME (`field00` is the world map); confirm is pressed until it is loaded
    goto X Z [RADIUS]      walk to the point
    exit X Z NAME          walk towards the point until map NAME is loaded; standing on the point, press confirm (a prompt taken there)
    press BUTTON           one press (`confirm` and `cancel` are the region's buttons), then 1 s
    stick X Y SECONDS      one blind push (y negative is up), for the rare spot where the position is not Luke's
    grab X Y SECONDS       the same push with confirm held: Luke takes hold of the crate in front of him and moves it
    scene [SECONDS]        let SECONDS of the program's time pass, then press confirm until Luke walks again
    wait SECONDS           let the program run
    shot NAME              a picture, OUTDIR/NAME.png

A step that does not succeed ends the run with status 4 and a picture `OUTDIR/stuck.png`. The card of the run, OUTDIR/card.ps2, keeps what was saved.
Pictures and cards are game data: keep them out of git.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ps2_continue  # noqa: E402

# Static addresses, the same in every map: the field camera's eye (its target 16 bytes on), the pointer to the player's actor, and Luke's x, y, z on the
# world map. The undub has the US ones.
US = (0x5F4F70, 0x5E55F0, 0x64B088)
JP = (0x5F7870, 0x5E7F00, 0x62CAC8)
WORLD = "field00"  # the world map: no actor, and the field camera's vectors do not say where its camera looks
BODY = 0x104  # actor + BODY: pointer to its body
POSITION = 0x18  # body + POSITION: x, y, z

MAP_LINE = re.compile(r"(?:setup mapfile name -----> \[map/|\[(?=field\d+\.sb7\]))(\w+)\.(?:pkb|sb7)\]")  # the world map has only its script
STEP = 0.25  # seconds of the program's time between two looks at the position
START = 1.0  # seconds that surely turn a standing Luke and get him going (0.5 s towards behind him do not move him)
MOVED = 20.0  # units: less than this in one step is standing still (walking covers about 140)
LONG = 1e6  # a stick hold that never ends by itself: `gstick` lets go with a timed event, which would also let go a later hold
TURNS = (90, -90, 135, -135, 180)  # degrees tried when standing against something


class WalkError(Exception):
    pass


def stick_for(delta: tuple[float, float], eye: tuple[float, float], target: tuple[float, float], turn: float = 0.0) -> tuple[float, float]:
    """The stick (x, y; y negative is up) that walks Luke along `delta` (world x, z) under a camera at `eye` looking at `target`, turned by `turn` degrees."""
    fx, fz = target[0] - eye[0], target[1] - eye[1]
    n = math.hypot(fx, fz)
    fx, fz = (fx / n, fz / n) if n else (0.0, -1.0)
    d = math.hypot(*delta)
    if not d:
        return 0.0, 0.0
    ahead = (delta[0] * fx + delta[1] * fz) / d
    side = (delta[1] * fx - delta[0] * fz) / d  # the component along the camera's right, (-fz, fx)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return side * c + ahead * s, side * s - ahead * c


def parse_route(text: str) -> list[tuple[str, list]]:
    """[(verb, arguments)] of a route file; numbers are floats. Raises ValueError with the line number."""
    shapes = {"map": ("s",), "goto": ("f", "f", "f?"), "exit": ("f", "f", "s"), "press": ("s",), "stick": ("f", "f", "f"), "grab": ("f", "f", "f"), "scene": ("f?",), "wait": ("f",), "shot": ("s",)}
    steps = []
    for no, line in enumerate(text.splitlines(), 1):
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        verb, args = words[0], words[1:]
        shape = shapes.get(verb)
        if shape is None or not sum(not k.endswith("?") for k in shape) <= len(args) <= len(shape):
            raise ValueError(f"line {no}: bad step: {line.strip()}")
        try:
            steps.append((verb, [a if k == "s" else float(a) for a, k in zip(args, shape)]))
        except ValueError:
            raise ValueError(f"line {no}: not a number: {line.strip()}") from None
    return steps


class Game:
    """A `game_run` driven through a FIFO; held between commands once `run` has been sent."""

    def __init__(self, cmd: list[str], out: Path, cwd: Path | None = None):
        self.out = out
        fifo = out / "ctl"
        fifo.unlink(missing_ok=True)
        os.mkfifo(fifo)
        self.log = out / "err.txt"
        with open(self.log, "wb") as err, open(out / "out.txt", "wb") as std:
            self.proc = subprocess.Popen([*cmd, "--log-times", "--control", str(fifo)], stdout=std, stderr=err, cwd=cwd)
        self.ctl = open(fifo, "w")
        self.seen = 0
        self.maps: list[str] = []

    def send(self, *commands: str, timeout: float = 900) -> str:
        """Sends the commands and returns the log they produced, once the runner has taken all of them (it answers the `time` sent behind them)."""
        self.ctl.write("".join(c + "\n" for c in commands) + "time\n")
        self.ctl.flush()
        start = time.monotonic()
        while True:
            with open(self.log, "rb") as f:
                f.seek(self.seen)
                new = f.read()
            mark = new.rfind(b"control: time ")
            if mark >= 0 and b"\n" in new[mark:]:
                end = new.index(b"\n", mark) + 1
                self.seen += end
                text = new[:end].decode("latin-1")
                self.maps += MAP_LINE.findall(text)
                return text
            if self.proc.poll() is not None:
                raise WalkError(f"the runner ended with status {self.proc.returncode}: {new[-600:].decode('latin-1')}")
            if time.monotonic() - start > timeout:
                raise WalkError(f"the runner did not answer in {timeout:g} s: {commands}")
            time.sleep(0.005)

    def read(self, address: int, size: int) -> bytes:
        dump = self.out / "mem.bin"
        self.send(f"dump {address:#x} {size:#x} {dump}")
        return dump.read_bytes()

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        self.ctl.close()


class Walker:
    def __init__(self, game, confirm: str = "cross", cancel: str = "circle", say=lambda text: None, addresses: tuple[int, int, int] = US):
        self.game, self.confirm, self.cancel, self.say = game, confirm, cancel, say
        self.eye, self.player, self.world = addresses
        # Where "up" on the stick leads on the world map (x, z): learnt from each step taken. South after a load.
        self.heading = (0.0, 1.0)

    @property
    def map(self) -> str:
        return self.game.maps[-1] if self.game.maps else ""

    def camera(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """(eye, target) of the follow camera."""
        v = struct.unpack("<7f", self.game.read(self.eye, 28))
        return v[0:3], v[4:7]

    def position(self) -> tuple[float, float, float] | None:
        """Where Luke is; None while there is no actor of his (title, loading)."""
        if self.map == WORLD:
            return struct.unpack("<3f", self.game.read(self.world, 12))
        address = self.player
        for offset in (BODY, POSITION):
            address = struct.unpack("<I", self.game.read(address, 4))[0]
            if not 0x100000 <= address < 0x2000000:
                return None
            address += offset
        return struct.unpack("<3f", self.game.read(address, 12))

    def moved(self, before: tuple | None) -> float:
        """How far Luke is from `before` on the ground."""
        after = self.position()
        return math.hypot(after[0] - before[0], after[2] - before[2]) if before and after else 0.0

    def run(self, seconds: float):
        self.game.send(f"run {seconds:g}")

    def press(self, button: str, hold: float = 0.1, then: float = 1.0):
        button = {"confirm": self.confirm, "cancel": self.cancel}.get(button, button)
        self.game.send(f"gpress {button} {hold:g}", f"run {then:g}")

    def hold(self, x: float, y: float, seconds: float):
        """The stick at (x, y) from now on; the program runs `seconds`."""
        self.game.send(f"gstick {x:.3f} {y:.3f} {LONG:.0f}", f"run {seconds:g}")

    def release(self, seconds: float = 0.0):
        self.game.send(f"gstick 0 0 {LONG:.0f}", *([f"run {seconds:g}"] if seconds else []))

    def push(self, x: float, y: float, seconds: float):
        self.hold(x, y, seconds)
        self.release()

    def grab(self, x: float, y: float, seconds: float):
        """Moves what Luke stands at: confirm held (it takes hold after a second) while the stick pushes."""
        self.game.send(f"gpress {self.confirm} {seconds + 2:g}", "run 1")
        self.hold(x, y, seconds)
        self.release(2.0)

    def goto(self, x: float, z: float, radius: float = 70.0, until: str = "", limit: float = 600.0) -> None:
        """Walks to (x, z). With `until`, walks towards it until that map is loaded. Dialogues, scenes and battles on the way are confirmed away.
        Raises WalkError after `limit` seconds of the program's time, or when another map than `until` is loaded."""
        here = self.map
        spent, still, confirms, turn, turn_left = 0.0, 0, 0, 0, 0
        turns = 0
        while spent < limit:
            if self.map != here:
                if until and self.map == until:
                    self.release(2.0)
                    return
                if until and self.map.startswith("_"):  # a battle's own map: fought out by the confirm presses below
                    pass
                elif not self.map.startswith("_") and self.map != here:
                    raise WalkError(f"map {self.map} loaded on the way in {here}")
            here_now = self.position()
            if here_now:
                dx, dz = x - here_now[0], z - here_now[2]
                if math.hypot(dx, dz) <= radius:
                    self.release(STEP)
                    if not until:
                        return
                    self.press(self.confirm)  # an exit that is a prompt to be taken where he stands
                    spent += 1.5
                    continue
                if self.map == WORLD:
                    eye, target = (0.0, 0.0), self.heading
                else:
                    e, t = self.camera()
                    eye, target = (e[0], e[2]), (t[0], t[2])
                sx, sy = stick_for((dx, dz), eye, target, TURNS[turn] if turn_left else 0.0)
                self.hold(sx, sy, STEP)
                if self.map == WORLD:
                    self.learn_heading(here_now, sx, sy)
            else:
                self.run(STEP)
            spent += STEP
            turn_left = max(0, turn_left - 1)
            # In a battle (a map named _*) the actor moves on its own: only the confirm presses count there.
            if not self.map.startswith("_") and self.moved(here_now) >= MOVED:
                still, confirms = 0, 0
                continue
            still += 1
            if still * STEP < START + STEP:
                continue
            still = 0
            confirms += 1
            self.release(STEP)
            self.press(self.confirm, then=0.8)
            spent += 0.9
            if confirms >= 3:
                turn, turns, turn_left, confirms = turns % len(TURNS), turns + 1, 4, 0
                self.say(f"blocked at {self.where()}, turning {TURNS[turn]}")
        raise WalkError(f"did not reach {until or (x, z)} in {limit:g} s (at {self.where()} in {self.map})")

    def learn_heading(self, before: tuple, x: float, y: float) -> None:
        """The world map's heading from the way the stick (x, y) just took Luke from `before`. A short move (turning round, sliding along a slope) tells
        nothing."""
        after = self.position()
        if not after or math.hypot(after[0] - before[0], after[2] - before[2]) < 5 * MOVED:
            return
        a = math.atan2(after[2] - before[2], after[0] - before[0]) - math.atan2(x, -y)
        self.heading = (math.cos(a), math.sin(a))

    def where(self) -> str:
        p = self.position()
        return f"{p[0]:.0f} {p[2]:.0f}" if p else "no actor"

    def scene(self, at_least: float = 0.0, limit: float = 900.0) -> None:
        """Lets `at_least` seconds pass, then presses confirm until Luke walks again. He is tried after every press: once the dialogue is over, one more
        confirm would take whatever prompt he stands at (the way out of the woods at the entrance)."""
        if at_least:
            self.run(at_least)
        spent = at_least
        while spent < limit:
            if self.walks():
                return
            self.press(self.confirm, then=1.5)
            spent += 1.6
        raise WalkError(f"the scene in {self.map} did not end in {limit:g} s")

    def walks(self) -> bool:
        """True when the stick moves Luke. He is pushed only until he moves: a long push can walk him out of the map he has just entered."""
        for x, y in ((1.0, 0.0), (-1.0, 0.0), (0.0, -1.0), (0.0, 1.0)):
            before = self.position()
            for _ in range(round(START / STEP)):
                self.hold(x, y, STEP)
                if self.moved(before) >= MOVED:
                    break
            self.release()
            if self.moved(before) < MOVED:
                continue
            # A scene also moves actors: he has to stop once the stick is let go.
            self.run(START)
            rest = self.position()
            self.run(STEP)
            if self.position() == rest:
                return True
        return False

    def do(self, verb: str, args: list) -> None:
        if verb == "map":
            for _ in range(300):
                if self.map == args[0]:
                    return
                self.press(self.confirm, then=2.0)  # a voiced line takes no faster press
            raise WalkError(f"in map {self.map}, not {args[0]}")
        elif verb == "goto":
            self.goto(args[0], args[1], *args[2:])
        elif verb == "exit":
            if self.map != args[2]:  # a scene before it may have gone through already (the cabin door on JP)
                self.goto(args[0], args[1], until=args[2])
        elif verb == "press":
            self.press(args[0])
        elif verb == "stick":
            self.push(args[0], args[1], args[2])
        elif verb == "grab":
            self.grab(*args)
        elif verb == "scene":
            self.scene(*args)
        elif verb == "wait":
            self.run(args[0])
        else:
            self.game.send(f"screenshot {self.game.out / (args[0] + '.png')}")


def load_save(game, slot: int, jp: bool, out: Path):
    """From the title to the save of `slot` (tools/ps2_continue.py), then 10 s for the field to settle."""
    files = ps2_continue.build(slot, str(out), "load", jp)
    for name, text in files.items():
        (out / name).write_text(text, "utf-8")
    game.send(*[l for l in files["load.flow"].splitlines() if not l.startswith("#")], "run 10")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run"), p.add_argument("exe"), p.add_argument("iso"), p.add_argument("card"), p.add_argument("out"), p.add_argument("route", nargs="+")
    p.add_argument("--jp", action="store_true")
    p.add_argument("--load", type=int, metavar="SLOT", help="load this save slot from the title first")
    a = p.parse_args(argv)
    steps = [step for route in a.route for step in parse_route(Path(route).read_text("utf-8"))]
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(a.card, out / "card.ps2")
    game = Game(["nice", "-n", "19", "ionice", "-c3", a.run, a.exe, "--iso", a.iso, "--memcard", str(out / "card.ps2"), "--headless", "--gs", "gl", "--speed"], out)
    walker = Walker(game, "circle" if a.jp else "cross", "cross" if a.jp else "circle", say=lambda t: print(t, flush=True), addresses=JP if a.jp else US)
    try:
        if a.load:
            load_save(game, a.load, a.jp, out)
        for verb, args in steps:
            print(f"[{walker.map}] {verb} {' '.join(map(str, args))}", flush=True)
            walker.do(verb, args)
        return 0
    except WalkError as e:
        print(f"ps2_walk: {e}", file=sys.stderr)
        if game.proc.poll() is None:
            game.send(f"screenshot {out / 'stuck.png'}")
        return 4
    finally:
        game.close()


if __name__ == "__main__":
    sys.exit(main())
