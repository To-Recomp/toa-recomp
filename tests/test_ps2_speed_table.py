"""tools/ps2_speed_table.py: the speed lines of a run are cut by guest time and averaged per area."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ps2_speed_table as t  # noqa: E402

LOG = """[ee] noise
[speed] guest 10.0 s: 100.0 fps, 2.00x real time, 0.0 pictures shown per second; CPU per guest second: game_run:cs0 0.01, ps2-ee 0.10, ps2-gs 0.20, ps2-vu1 0.40
[speed] guest 12.0 s: 100.0 fps, 1.00x real time, 0.0 pictures shown per second; CPU per guest second: ps2-ee 0.30, ps2-gs 0.20, ps2-vu1 0.60, ps2-gs-row 0.05
[speed] guest 50.0 s: 60.0 fps, 0.50x real time, 0.0 pictures shown per second; CPU per guest second: no thread data
"""


def test_area_means_minimum_and_threads():
    a = t.area(t.parse(LOG), 0, 20)
    assert a["n"] == 2 and abs(a["mean"] - 1.5) < 1e-9 and a["min"] == 1.0
    assert abs(a["cpu"]["ps2-ee"] - 0.2) < 1e-9 and abs(a["cpu"]["ps2-vu1"] - 0.5) < 1e-9   # the row workers and cs0 are not summed in


def test_a_line_without_thread_data_counts_for_speed_only():
    a = t.area(t.parse(LOG), 40, 60)
    assert a["n"] == 1 and a["mean"] == 0.5 and a["cpu"]["ps2-ee"] == 0.0


def test_area_not_reached_is_none_and_says_so_in_the_table():
    assert t.area(t.parse(LOG), 100, 200) is None
    assert "not reached" in t.table([("run 1", "2.0", t.parse(LOG))], [("late", 100, 200)])
