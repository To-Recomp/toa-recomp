"""tools/flow_build.py: a frame script cut into the parts of a flow, one per place of the reference run."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import flow_build  # noqa: E402

LOG = """3ds-run: watch *0x4f5578+0x3dc: first 0x00000000 at frame 6
3ds-run: watch *0x4f5578+0x3dc: 0x00000288 at frame 100
3ds-run: watch *0x4f5578+0x3dc: 0x00000062 at frame 1000
3ds-run: watch *0x4f5578+0x3dc: 0x00000000 at frame 1003
3ds-run: watch *0x4f5578+0x3dc: 0x00000062 at frame 1006
3ds-run: watch *0x4f5578+0x3dc: 0x00000064 at frame 3000
3ds-run: watch *0x4f5578+0x3dc: 0x00000049 at frame 5000
"""
SCRIPT = """press A 1010f 8f
press A 1100f 8f every 100f until 1500f   # a series inside one place
stick 0 -156 2950f 100f
press A 2900f 8f every 100f until 3300f   # a series across the move to 0x64
press B 5100f 4f
"""


def _bits(v: float) -> str:
    import struct
    return f"0x{struct.unpack('<I', struct.pack('<f', v))[0]:08x}"


def _walk_log() -> str:
    """A run: map 0x10 until frame 5000, then map 0x11, in which it walks east 30 units every 10 frames from frame 5400 (x = 0 to 1770). The main menu is open from
    frame 5505 to 5525 (the samples at x = 330 and 360), a fight (mode 6) holds from frame 5800 to its end with the fight's own coordinates (x = 0)."""
    rows = ["watch M: first 0x00000010 at frame 0", "watch M: 0x00000011 at frame 5000", "watch MODE: first 0x00000003 at frame 0", "watch MENU: first 0x00000000 at frame 0"]
    events = [(5505, "watch MENU: 0x00000001"), (5525, "watch MENU: 0x00000000"), (5800, "watch MODE: 0x00000006")]
    for k in range(60):
        frame = 5400 + 10 * k
        x = 30.0 * k if frame < 5800 else 0.0
        events += [(frame, f"watch X: {_bits(x)}"), (frame, f"watch Z: {_bits(100.0)}")]
    events.append((6100, "watch MODE: 0x00000003"))
    return "\n".join(rows + [f"{text} at frame {frame}" for frame, text in sorted(events, key=lambda e: e[0])])


class RouteTests(unittest.TestCase):
    def test_route_keeps_the_field_walk_only(self):
        pts = flow_build.route(_walk_log(), "M", 0x11, "X", "Z", "MODE", 3, "MENU", step=1, skip=0)
        xs = [x for x, _ in pts]
        self.assertEqual(xs, [30.0 * k for k in range(40) if k not in (11, 12)])  # not the menu's two samples, not the fight's

    def test_route_thins_to_the_step_and_ends_at_the_last_position(self):
        pts = flow_build.route(_walk_log(), "M", 0x11, "X", "Z", "MODE", 3, "MENU", step=100, skip=0)
        xs = [x for x, _ in pts]
        self.assertTrue(all(b - a >= 100 for a, b in zip(xs, xs[1:-1])), xs)
        self.assertEqual((xs[0], xs[-1]), (0.0, 30.0 * 39))

    def test_route_ignores_the_start_of_the_visit(self):
        pts = flow_build.route(_walk_log(), "M", 0x11, "X", "Z", "MODE", 3, "MENU", step=1, skip=200)  # the first 200 frames of the visit end at frame 5200: nothing is lost
        self.assertEqual(len(pts), 38)
        pts = flow_build.route(_walk_log(), "M", 0x11, "X", "Z", "MODE", 3, "MENU", step=1, skip=500)  # frames 5500 on: the walk from k = 10 (x = 300)
        self.assertEqual(pts[0][0], 300.0)

    def test_route_overshoot_goes_on_along_the_last_heading(self):
        pts = flow_build.route(_walk_log(), "M", 0x11, "X", "Z", "MODE", 3, "MENU", step=100, skip=0, overshoot=250)
        self.assertEqual(pts[-2], (30.0 * 39, 100.0))
        self.assertAlmostEqual(pts[-1][0], 30.0 * 39 + 250)
        self.assertAlmostEqual(pts[-1][1], 100.0)

    def test_route_steer_lines(self):
        lines = flow_build.steer_lines([(10.0, 20.0), (30.4, 40.6)], "X", "Z", 80, 1500, "1 0 0 -1", final_radius=120)
        self.assertEqual(lines, ["steer X Z 10 20 80 1500f 1 0 0 -1", "steer X Z 30 41 120 1500f 1 0 0 -1"])


class FlowFilesTests(unittest.TestCase):
    FLOW = Path(__file__).resolve().parent.parent / "config" / "3ds-input" / "flow"

    def body(self, name: str) -> str:
        return "\n".join(l for l in (self.FLOW / name).read_text("utf-8").splitlines() if not l.startswith("#"))

    def test_jp_flow_is_the_us_flow_with_the_jp_words(self):
        us = self.body("to-engeve.flow")
        for a, b in (("*0x4f5578+0x3dc", "*0x4f0500+0x3dc"), ("*0x4fcf7c", "*0x4f7f04"), ("0x50b3dc", "0x506374"), ("0x4d0a1c", "0x4cba1c")):
            us = us.replace(a, b)
        self.assertEqual(us, self.body("jp-to-engeve.flow"))

    def test_jp_engeve_flows_are_the_us_flows_with_the_jp_words(self):
        # the scene flag is at the same distance from the map word in both builds (0x50b690 - 0x4f5578 = 0x506618 - 0x4f0500)
        for us_name, jp_name in (("engeve-inn.flow", "jp-engeve-inn.flow"), ("engeve-night.flow", "jp-engeve-night.flow")):
            us = self.body(us_name)
            for a, b in (("*0x4f5578+0x3dc", "*0x4f0500+0x3dc"), ("*0x4fcf7c", "*0x4f7f04"), ("0x50b3dc", "0x506374"), ("0x4d0a1c", "0x4cba1c"), ("0x50b690", "0x506618")):
                us = us.replace(a, b)
            self.assertEqual(us, self.body(jp_name), jp_name)

    def test_jp_cheagle_flows_are_the_us_flows_with_the_jp_words(self):
        for name in ("cheagle-woods.flow", "cheagle-ring.flow", "liger-queen.flow"):
            us = self.body(name)
            for a, b in (("*0x4f5578+0x3dc", "*0x4f0500+0x3dc"), ("*0x4fcf7c", "*0x4f7f04"), ("0x50b3dc", "0x506374"), ("0x50b690", "0x506618")):
                us = us.replace(a, b)
            self.assertEqual(us, self.body("jp-" + name), name)
            for line in us.splitlines():
                if line.startswith("gate "):
                    self.assertTrue(self.FLOW.parents[2].joinpath(line.split()[1]).is_file(), line)

    def test_items_flows_differ_from_the_night_flows_by_the_fight_gate_only(self):
        for night, items in (("engeve-night.flow", "engeve-items.flow"), ("jp-engeve-night.flow", "jp-engeve-items.flow")):
            a, b = self.body(night).splitlines(), self.body(items).splitlines()
            self.assertEqual(len(a), len(b))
            diff = [(x, y) for x, y in zip(a, b) if x != y]
            self.assertEqual(len(diff), 1, items)
            self.assertEqual(diff[0][0].replace("battle-loop.txt", "battle-items.txt"), diff[0][1])

    def test_every_played_file_exists_and_the_steer_lines_stay_in_their_place(self):
        text = (self.FLOW / "to-engeve.flow").read_text("utf-8")
        for line in text.splitlines():
            if line.startswith(("play ", "gate ")):
                self.assertTrue(Path(__file__).resolve().parent.parent.joinpath(line.split()[1]).is_file(), line)
            if line.startswith("steer "):
                self.assertTrue(line.split(" while ")[0].endswith(("==0x62", "==0x139", "==0x13a")), line)


class FlowBuildTests(unittest.TestCase):
    def test_places_skip_short_and_repeated_values(self):
        # 0x288 lasts 900 frames, 0x62 2000 (its flicker to 0 is ignored), 0x64 2000, and the last value has no end to measure
        self.assertEqual(flow_build.places(LOG, 150), [(0x288, 100), (0x62, 1000), (0x64, 3000), (0x49, 5000)])
        self.assertEqual(flow_build.places(LOG, 1000), [(0x62, 1000), (0x64, 3000), (0x49, 5000)])

    def test_parts_count_from_the_frame_of_their_place(self):
        parts = flow_build.split(SCRIPT, [1000, 3000, 5000])
        self.assertEqual(parts[0], ["press A 10f 8f", "press A 100f 8f every 100f until 500f", "stick 0 -156 1950f 100f", "press A 1900f 8f"])
        self.assertEqual(parts[1], ["press A 0f 8f every 100f until 300f"])
        self.assertEqual(parts[2], ["press B 100f 4f"])

    def test_every_event_lands_in_exactly_one_part(self):
        cuts = [1000, 3000, 5000]
        parts = flow_build.split(SCRIPT, cuts)
        back = []
        for cut, lines in zip(cuts, parts):
            for line in lines:
                for cmd, head, start, dur, period, until in flow_build.events(line):
                    back += [(cmd, tuple(head), cut + t, dur) for t in (range(start, until + 1, period) if period else [start])]
        want = [(c, tuple(h), t, d) for c, h, s, d, p, u in flow_build.events(SCRIPT) for t in (range(s, u + 1, p) if p else [s]) if t >= cuts[0]]
        self.assertEqual(sorted(back), sorted(want))

    def test_flow_waits_then_plays(self):
        files = flow_build.build(SCRIPT, LOG, "config/3ds-input/flow/x", "x", "*0x4f5578+0x3dc", 1000, 7000)
        flow = files["x.flow"].splitlines()
        waits = [l for l in flow if l.startswith("waitmem")]
        self.assertEqual(waits, [f"waitmem *0x4f5578+0x3dc {v} {t}f quit" for v, t in (("0x62", 7000), ("0x64", 7000), ("0x49", 7000))])
        # a place the reference needed more than half the timeout to reach gets twice the reference time
        slow = flow_build.build(SCRIPT.replace("press B 5100f", "press B 15100f"), LOG.replace("at frame 3000", "at frame 13000").replace("at frame 5000", "at frame 15000"), "d", "x", "0x1", 1000, 7000)["x.flow"]
        self.assertIn("waitmem 0x1 0x64 24000f quit", slow)
        self.assertIn("waitmem 0x1 0x49 7000f quit", slow)
        # a wait comes before the play of its own part, every file named by a play exists, the order is the order of the run
        plays = [l.split()[1] for l in flow if l.startswith("play")]
        self.assertEqual([Path(p).name for p in plays], ["x-00.txt", "x-01.txt", "x-02.txt"])
        for p in plays:
            self.assertIn(Path(p).name, files)
        self.assertLess(flow.index(waits[0]), flow.index(f"play {plays[0]}"))
        for fname, text in files.items():
            if fname.endswith(".txt"):
                for line in text.splitlines():
                    if not line.startswith("#"):
                        self.assertRegex(line, r"^(press \w+|stick -?\d+ -?\d+) \d+f \d+f( every \d+f until \d+f)?$")

    def test_a_log_without_places_and_a_wall_clock_script_are_refused(self):
        with self.assertRaises(ValueError):
            flow_build.build(SCRIPT, "nothing here", "d", "x", "0x1", 150, 100)
        with self.assertRaises(ValueError):
            flow_build.events("press A 1.5 0.3\n")


    def test_loop_after_recorded_inputs_then_clear(self):
        # place 0x64 is a battle: its recorded A series ends 300+8 frames in, the loop starts 60 later and the next wait allows its span
        files = flow_build.build(SCRIPT, LOG, "d", "t", "W", 150, 100, loops={0x64: ("press A 0f 10f every 50f until 400f\n", 5000)})
        part = files["t-02.txt"].splitlines()
        self.assertEqual(part[-1], "press A 368f 10f every 50f until 768f")
        lines = files["t.flow"].splitlines()
        i = lines.index("waitmem W 0x49 5000f quit")  # the wait for the place after the loop holds for the span of the loop, and drops what is left
        self.assertEqual(lines[i + 1], "clear")
        self.assertNotIn("clear", lines[:i])


PS2_LOG = """[ee @ 100.500] setup mapfile name -----> [map/gle_d00.pkb]
[ee @ 130.000] setup mapfile name -----> [map/_special_encount.pkb]
[ee @ 130.100] setup mapfile name -----> [map/gle_d00.pkb]
[ee @ 200.250] noise
[ee @ 300.000] setup mapfile name -----> [map/gle_d01e.pkb]
[ee @ 400.000] setup mapfile name -----> [map/gle_d02.pkb]
"""
PS2_SCRIPT = """press cross 110 0.3
press cross 120 0.3 every 2 until 126
stick 0 127 305 20
press circle 12000f 0.2
rstick 0 0 399.5 1
"""


PLACE = r"mapfile name -+> \[map/(\w+)\.pkb\]"
WAIT = r"map/{}\.pkb"


class Ps2FlowBuildTests(unittest.TestCase):
    def test_places_are_the_maps_that_lasted(self):
        # the battle map was left again after 0.1 s: it, and the repeated name around it, are one stay in gle_d00
        self.assertEqual(flow_build.places_ps2(PS2_LOG, PLACE, 5000), [("gle_d00", 100500), ("gle_d01e", 300000), ("gle_d02", 400000)])

    def test_parts_count_from_the_map_event_in_seconds(self):
        files = flow_build.build_ps2(PS2_SCRIPT, PS2_LOG, "x", "t", PLACE, WAIT, 5, 60)
        # gle_d00 entered at 100.5 s: the crosses at 110 and 120..126; the circle (12000 frames = 200.2 s) is still in it
        self.assertEqual(files["t-00.txt"].splitlines()[1:], ["press cross 9.500 0.300", "press cross 19.500 0.300 every 2.000 until 25.500", "press circle 99.700 0.200"])
        # gle_d01e entered at 300 s; gle_d02 (400 s) has nothing after it in the script, so it gets no part
        self.assertEqual(files["t-01.txt"].splitlines()[1:], ["stick 0 127 5.000 20.000", "rstick 0 0 99.500 1.000"])
        self.assertNotIn("t-02.txt", files)

    def test_flow_waits_on_the_log_line_then_plays(self):
        files = flow_build.build_ps2(PS2_SCRIPT, PS2_LOG, "cfg/x", "t", PLACE, WAIT, 5, 60)
        flow = files["t.flow"].splitlines()
        waits = [line for line in flow if line.startswith("waitlog")]
        # at least 60 s; gle_d01e came 199.5 s after gle_d00, twice that is 399
        self.assertEqual(waits, ["waitlog map/gle_d00\\.pkb 60.000 quit", "waitlog map/gle_d01e\\.pkb 399.000 quit"])
        for w in waits:
            self.assertEqual(len(w.split()), 4)  # the control command splits at spaces: the regular expression is one word
        plays = [line for line in flow if line.startswith("play")]
        self.assertEqual(plays, ["play cfg/x/t-00.txt", "play cfg/x/t-01.txt"])
        self.assertLess(flow.index(waits[0]), flow.index(plays[0]))
        self.assertLess(flow.index(plays[0]), flow.index(waits[1]))

    def test_parts_are_plain_scripts(self):
        files = flow_build.build_ps2(PS2_SCRIPT, PS2_LOG, "x", "t", PLACE, WAIT, 5, 60)
        for fname, text in files.items():
            if fname.endswith(".txt"):
                for line in text.splitlines():
                    if not line.startswith("#"):
                        self.assertRegex(line, r"^(press \w+|r?stick -?\d+ -?\d+) \d+\.\d{3} \d+\.\d{3}( every \d+\.\d{3} until \d+\.\d{3})?$")

    def test_battle_loop_in_seconds(self):
        script = PS2_SCRIPT + "press circle 410 0.2\n"
        files = flow_build.build_ps2(script, PS2_LOG, "d", "t", PLACE, WAIT, 5, 60, loops={"gle_d01e": ("press cross 0 0.1 every 1 until 20\n", 900000)})
        # the recorded inputs of gle_d01e end at 99.5 + 1 s, the loop starts 60 frames (1.001 s) later
        self.assertEqual(files["t-01.txt"].splitlines()[-1], "press cross 101.501 0.100 every 1.000 until 121.501")
        lines = files["t.flow"].splitlines()
        i = lines.index("waitlog map/gle_d02\\.pkb 900.000 quit")  # the wait that follows the loop holds for its span, then drops what is left
        self.assertEqual(lines[i + 1], "clear")
        self.assertNotIn("clear", lines[:i])

    def test_a_log_without_timed_places_is_refused(self):
        with self.assertRaises(ValueError):
            flow_build.build_ps2(PS2_SCRIPT, "[ee] setup mapfile name -----> [map/a.pkb]\n", "x", "t", PLACE, WAIT, 5, 60)


if __name__ == "__main__":
    unittest.main()
