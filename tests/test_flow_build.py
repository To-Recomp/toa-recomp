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


if __name__ == "__main__":
    unittest.main()
