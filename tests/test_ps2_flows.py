"""config/ps2-input/flow/*.flow: control files for `game_run --control` (scripts/ps2-flow.sh) that wait for the game's own log lines; tools/ps2_continue.py."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ps2_continue  # noqa: E402

FLOW = ROOT / "config" / "ps2-input" / "flow"
TIME = r"\d+(?:\.\d+)?f?"
PRESS = re.compile(rf"^press (up|down|left|right|cross|circle|start|r1|l1|triangle|square) ({TIME}) ({TIME})(?: every ({TIME}) until ({TIME}))?$")
STICK = re.compile(rf"^r?stick -?\d+ -?\d+ ({TIME}) ({TIME})$")
FLOWS = sorted(FLOW.glob("*.flow"))


def commands(path):
    return [line.split() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]


def test_there_are_flows():
    assert FLOWS


@pytest.mark.parametrize("path", FLOWS, ids=lambda p: p.name)
def test_flow_commands_are_known_and_a_lost_place_ends_the_run(path):
    for w in commands(path):
        where = f"{path.name}: {' '.join(w)}"
        if w[0] == "waitlog":
            # the control command splits at spaces: REGEX TIMEOUT quit, nothing else; a flow that lost its place must end, not press on
            assert len(w) == 4 and w[3] == "quit", where
            re.compile(w[1])
            assert float(w[2]) > 0, where
        elif w[0] == "play":
            assert len(w) == 2 and (ROOT / w[1]).is_file(), where
        elif w[0] == "include":
            assert len(w) == 2 and (FLOW / f"{w[1]}.flow").is_file(), where
        elif w[0] == "wait":
            assert len(w) == 2 and float(w[1]) > 0, where
        elif w[0] == "screenshot":
            assert len(w) == 2 and w[1].startswith("OUT/"), where  # ps2-flow.sh puts them into the run's folder
        elif w[0] in ("clear", "quit"):
            assert len(w) <= 2, where
        else:
            pytest.fail(f"unknown command: {where}")


@pytest.mark.parametrize("path", sorted(FLOW.glob("*.txt")), ids=lambda p: p.name)
def test_flow_parts_are_input_scripts(path):
    lines = [x.strip() for x in path.read_text(encoding="utf-8").splitlines() if x.strip() and not x.lstrip().startswith("#")]
    assert lines
    for line in lines:
        assert PRESS.match(line) or STICK.match(line), f"{path.name}: {line}"


@pytest.mark.parametrize("slot", [1, 2, 3, 6])
@pytest.mark.parametrize("jp", [False, True])
def test_continue_goes_up_past_the_top_then_down_to_the_slot(slot, jp):
    name = "c"
    files = ps2_continue.build(slot, "d", name, jp)
    ok = "circle" if jp else "cross"
    part = [line for line in files["c-03.txt"].splitlines() if not line.startswith("#")]
    ups = [line for line in part if line.startswith("press up")]
    downs = [line for line in part if line.startswith("press down")]
    # the list opens on the slot saved last: enough presses of up for the whole list, then exactly slot-1 presses of down, then the confirm, in that order
    assert len(ups) == 1 and f"until {0.5 * (ps2_continue.ROWS - 1):g}" in ups[0]
    assert ps2_continue.ROWS >= 7
    assert (len(downs) == 1) == (slot > 1)
    taps = 0
    if downs:
        m = PRESS.match(downs[0])
        start, period, until = float(m.group(2)), float(m.group(4)), float(m.group(5))
        taps = round((until - start) / period) + 1
        assert start > 0.5 * (ps2_continue.ROWS - 1) + 0.12  # after the last up
    assert taps == slot - 1
    assert part[-1].startswith(f"press {ok} ")
    assert not any(" cross " in f" {line} " for line in "".join(files.values()).splitlines() if jp and not line.startswith("#"))
    flow = files["c.flow"]
    assert flow.index("map/title") < flow.index("BinManager") < flow.index("setup\\smapfile")


def test_committed_continue_flows_are_what_the_tool_writes():
    for slot in (1, 2, 3, 4):
        for jp in (False, True):
            name = f"continue-slot{slot}" + ("-jp" if jp else "")
            for fname, text in ps2_continue.build(slot, "config/ps2-input/flow", name, jp).items():
                assert (FLOW / fname).read_text(encoding="utf-8") == text, fname


def swap_confirm(text):
    return re.sub(r"\b(cross|circle)\b", lambda m: "circle" if m.group(1) == "cross" else "cross", text)


# part 05 on JP is taps and walking in turn, not a US recording: not compared
@pytest.mark.parametrize("jp", sorted(FLOW.glob("tataroo-engeve-jp-0[1-4].txt")), ids=lambda p: p.name)
def test_jp_flow_part_is_the_us_part_with_cross_and_circle_swapped(jp):
    us = FLOW / jp.name.replace("-jp-", "-")
    body = lambda p: [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]  # noqa: E731
    assert [swap_confirm(l) for l in body(us)] == body(jp)
