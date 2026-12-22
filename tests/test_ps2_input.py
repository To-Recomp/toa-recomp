"""The PS2 input scripts in config/ps2-input/: every line is a valid event, and each JP copy is its US script with circle for cross.

The JP game confirms with circle and cancels with cross, the US game and the undub (a US executable) the other way round; the JP scripts
are copies, so a timing fixed in one must be fixed in the other.
"""
import re
from pathlib import Path

import pytest

DIR = Path(__file__).resolve().parents[1] / "config" / "ps2-input"
BUTTONS = {"select", "l3", "r3", "start", "up", "right", "down", "left", "l2", "r2", "l1", "r1", "triangle", "circle", "cross", "square"}
TIME = r"\d+(?:\.\d+)?f?"
PRESS = re.compile(rf"^press (\w+) ({TIME}) ({TIME})(?: every ({TIME}) until ({TIME}))?$")


def events(path):
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.lstrip().startswith("#")]


@pytest.mark.parametrize("path", sorted(DIR.glob("*.txt")), ids=lambda p: p.name)
def test_every_line_is_a_press_of_a_known_button(path):
    lines = events(path)
    assert lines
    for line in lines:
        m = PRESS.match(line)
        assert m, line
        assert m.group(1) in BUTTONS, line


@pytest.mark.parametrize("jp", sorted(DIR.glob("*-jp.txt")), ids=lambda p: p.name)
def test_jp_script_is_the_us_script_with_circle_for_cross(jp):
    us = DIR / jp.name.replace("-jp.txt", ".txt")
    assert [l.replace("cross", "circle") for l in events(us)] == events(jp)
    assert not any("cross" in l for l in events(jp))
