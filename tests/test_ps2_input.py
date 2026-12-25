"""The PS2 input scripts in config/ps2-input/: every line is a valid event, and each JP copy is its US script with cross and circle swapped.

The JP game confirms with circle and cancels with cross, the US game and the undub (a US executable) the other way round; the JP battle
puts the normal attack on circle and the arte on cross (the tutorial says so), so the two buttons swap. The JP scripts are copies, so a timing fixed in one must be fixed in the other.
"""
import re
from pathlib import Path

import pytest

DIR = Path(__file__).resolve().parents[1] / "config" / "ps2-input"
BUTTONS = {"select", "l3", "r3", "start", "up", "right", "down", "left", "l2", "r2", "l1", "r1", "triangle", "circle", "cross", "square"}
TIME = r"\d+(?:\.\d+)?f?"
STICK = re.compile(rf"^r?stick (-?\d+) (-?\d+) ({TIME}) ({TIME})$")
PRESS = re.compile(rf"^press (\w+) ({TIME}) ({TIME})(?: every ({TIME}) until ({TIME}))?$")


def events(path):
    return [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")]


@pytest.mark.parametrize("path", sorted(DIR.glob("*.txt")), ids=lambda p: p.name)
def test_every_line_is_a_press_of_a_known_button(path):
    lines = events(path)
    assert lines
    for line in lines:
        if STICK.match(line):
            continue
        m = PRESS.match(line)
        assert m, line
        assert m.group(1) in BUTTONS, line


def swap_confirm(line):
    return re.sub(r"\b(cross|circle)\b", lambda m: "circle" if m.group(1) == "cross" else "cross", line)


@pytest.mark.parametrize("jp", sorted(DIR.glob("*-jp.txt")), ids=lambda p: p.name)
def test_jp_script_is_the_us_script_with_cross_and_circle_swapped(jp):
    us = DIR / jp.name.replace("-jp.txt", ".txt")
    assert [swap_confirm(l) for l in events(us)] == events(jp)



def shifted(line, seconds):
    m = PRESS.match(line)
    at = float(m.group(2)) + seconds
    out = f"press {m.group(1)} {at:g} {m.group(3)}"
    if m.group(4):
        out += f" every {m.group(4)} until {float(m.group(5)) + seconds:g}"
    return out


@pytest.mark.parametrize("name", ["walk", "to-save-point", "save"])
def test_cardwarn_script_is_the_script_40_seconds_later(name):
    """With no card or a full one the game asks "Start game anyway?" at boot and the opening movie starts only after the answer
    (new-game-cardwarn.txt), so the whole run is 40 s later; 40 keeps the confirm taps (4 s) and the d-pad cycles (10 s) in phase."""
    assert [shifted(l, 40) for l in events(DIR / f"{name}.txt")] == events(DIR / f"{name}-cardwarn.txt")
