#!/usr/bin/env python3
"""A seeded random walk as a `game_run --script` file (config/ps2-input format), for places where the way on is not known and random fights must be got through.

    tools/ps2_randwalk.py SEED SECONDS [--segment 1.8] [--fight 0.7] [--bias down-right] > walk.txt

Every SEGMENT seconds the left stick is pushed in another direction (drawn from a table weighted to the bias), cross is pressed every FIGHT seconds (the
random fights are got through with the normal attack). The same SEED gives the same file; try seeds until a flow that plays the file and waits for the
map line of the exit (`waitlog map/NAME\\.pkb`) gets there, then keep that file in config/ps2-input/flow. Stick axes are -127..127, y negative is down.
"""
import argparse
import random
import sys

TABLES = {
    "down-right": [(127, -127)] * 5 + [(0, -127)] * 7 + [(-127, -127)] * 9 + [(127, 0)] * 7 + [(-127, 0)] * 4 + [(127, 127)] * 3 + [(0, 127)],
    "uniform": [(x, y) for x in (-127, 0, 127) for y in (-127, 0, 127) if (x, y) != (0, 0)],
}


def walk(seed: int, seconds: float, segment: float = 1.8, fight: float = 0.7, bias: str = "down-right") -> str:
    rng = random.Random(seed)
    table = TABLES[bias]
    lines = [f"# random walk, seed {seed}, {bias}, segments of {segment:g} s, cross every {fight:g} s (tools/ps2_randwalk.py)"]
    t = 0.0
    while t < seconds:
        x, y = rng.choice(table)
        lines.append(f"stick {x} {y} {t:.2f} {segment:g}")
        t += segment
    lines.append(f"press cross 0 0.1 every {fight:g} until {seconds:g}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("seed", type=int), p.add_argument("seconds", type=float)
    p.add_argument("--segment", type=float, default=1.8), p.add_argument("--fight", type=float, default=0.7), p.add_argument("--bias", choices=sorted(TABLES), default="down-right")
    a = p.parse_args(argv)
    sys.stdout.write(walk(a.seed, a.seconds, a.segment, a.fight, a.bias))
    return 0


if __name__ == "__main__":
    sys.exit(main())
