"""tools/ps2_control_log.py: the control lines of a runner log become script events, nothing else does."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ps2_control_log as t  # noqa: E402

LOG = """[ee] music MAIN restart
control: cross held from 412.660 s to 412.960 s of the program's time
control: unknown button foo
control: held at 420.000 s of the program's time
control: down held from 430 s to 431.5 s of the program's time
screenshot 512x448 written to a.png at 431.6 s of the program's time
"""


def test_only_control_press_lines_are_converted():
    assert t.convert(LOG) == ["press cross 412.660 0.300", "press down 430.000 1.500"]


def test_shift_moves_every_start():
    assert t.convert(LOG, 10) == ["press cross 422.660 0.300", "press down 440.000 1.500"]


def test_converted_lines_are_valid_script_events():
    import re
    from test_ps2_input import PRESS
    assert all(PRESS.match(l) for l in t.convert(LOG))


def test_range_keeps_the_presses_that_start_inside_it():
    assert t.convert(LOG, start=420, end=500) == ["press down 430.000 1.500"]
    assert t.convert(LOG, end=420) == ["press cross 412.660 0.300"]
