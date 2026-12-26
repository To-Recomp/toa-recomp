"""tools/ps2_randwalk.py: the same seed gives the same walk, and the file is in the script format of config/ps2-input."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ps2_randwalk as w  # noqa: E402


def test_same_seed_same_walk_other_seed_other_walk():
    assert w.walk(5, 30) == w.walk(5, 30)
    assert w.walk(5, 30) != w.walk(6, 30)


def test_segments_cover_the_time_and_fights_are_pressed():
    lines = [l for l in w.walk(1, 9, segment=2).splitlines() if not l.startswith("#")]
    sticks = [l.split() for l in lines if l.startswith("stick")]
    assert [float(s[3]) for s in sticks] == [0.0, 2.0, 4.0, 6.0, 8.0] and all(s[4] == "2" for s in sticks)
    assert all(-127 <= int(s[1]) <= 127 and -127 <= int(s[2]) <= 127 for s in sticks)
    assert lines[-1] == "press cross 0 0.1 every 0.7 until 9"
