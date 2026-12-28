"""tools/ps2_soak.py: what counts as a hang, a crash and a desync of a flow, and the flow a run plays."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ps2_soak as t  # noqa: E402


def line(guest, pictures):
    return f"[speed] guest {guest:.1f} s: 59.8 fps, 1.00x real time, {pictures:.1f} pictures shown per second; CPU per guest second: ps2-ee 0.2"


def test_speed_line_is_parsed():
    assert t.parse_speed(line(12.5, 49.9)) == (12.5, 1.0, 49.9)
    assert t.parse_speed("[ee @ 12.5] music fade") is None


def test_a_run_that_stops_drawing_is_hung_after_the_limit_not_before():
    w = t.Watch()
    for i in range(59):
        w.feed((i, 1.0, 0.0), float(i))
    assert not w.hung(60)
    w.feed((59, 1.0, 0.0), 59.0)
    assert w.hung(60)


def test_a_picture_or_a_stall_resets_the_count():
    w = t.Watch()
    for i in range(50):
        w.feed((i, 1.0, 0.0), float(i))
    w.feed((50, 1.0, 12.0), 50.0)
    assert w.zero == 0
    for i in range(30):
        w.feed((51 + i, 1.0, 0.0), 51.0 + i, stalled=True)
    assert w.zero == 0 and not w.hung(60)


def test_no_speed_line_for_long_is_silence_but_not_during_a_stall():
    w = t.Watch()
    assert not w.silent(1000.0)  # nothing printed yet: the boot is not a hang
    w.feed((1, 1.0, 50.0), 10.0)
    assert not w.silent(10.0 + t.NO_SPEED_S)
    assert w.silent(10.0 + t.NO_SPEED_S + 1)
    assert not w.silent(10.0 + t.NO_SPEED_S + 1, stalled=True)


def test_a_waitlog_that_ends_the_run_is_a_hang_only_if_the_pictures_had_stopped():
    log = "control: waitlog map/ani_t00e\\.pkb: no match in the time given (now 970.056 s of the program's time)\n"
    still = [(i, 1.0, 0.0) for i in range(15)]
    moving = still[:14] + [(15, 1.0, 49.9)]
    assert t.classify(4, still, log)[0] == "HANG"
    verdict, note = t.classify(4, moving, log)
    assert verdict == "DESYNC" and "ani_t00e" in note


def test_exit_statuses():
    assert t.classify(0, [], "")[0] == "OK"
    assert t.classify(3, [], "stopped after 850.0 s:")[0] == "OK"
    assert t.classify(-11, [], "")[0] == "CRASH"
    verdict, note = t.classify(1, [], "stopped: execution runs off the recompiled code at 0x686f40\n")
    assert verdict == "CRASH" and "0x686f40" in note


def test_a_flow_that_went_on_after_a_missed_waitlog_is_a_desync_even_with_status_0():
    log = "control: waitlog map/ani_t00e\\.pkb: no match in the time given (now 970.0 s of the program's time)\n"
    assert t.classify(0, [], log)[0] == "DESYNC"


def test_expanded_flow_includes_its_parts_names_the_output_and_ends_in_quit(tmp_path):
    text = t.expand_flow("tataroo-engeve", "", tmp_path)
    lines = text.splitlines()
    assert not any(l.startswith("include ") for l in lines)
    assert any(l.startswith("play config/ps2-input/flow/continue-slot2-01") for l in lines)  # included from continue-slot2
    assert f"screenshot {tmp_path}/market.png" in lines
    assert lines[-1] == "quit" and lines.count("quit") == 1


def test_a_flow_without_a_quit_of_its_own_gets_one_and_the_jp_copy_is_used(tmp_path):
    jp = t.expand_flow("continue-slot2", "-jp", tmp_path)
    assert jp.splitlines()[-1] == "quit"
    assert "continue-slot2-jp-01" in jp


def test_diag_flow_goes_on_after_a_missed_waitlog_and_takes_a_picture(tmp_path):
    d = t.diag_flow("waitlog map/a\\.pkb 100 quit\nwait 5\nquit\n", tmp_path).splitlines()
    assert d[0] == "waitlog map/a\\.pkb 100" and d[1].startswith(f"screenshot {tmp_path}/diag-")
    assert d[-1] == "quit"
