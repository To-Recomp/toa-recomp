"""config/3ds-input scripts: same grammar as `3ds-run --script`, and timed in frames (a wall-clock script does not replay on a loaded host)."""
import re
import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "config" / "3ds-input"
TIME = re.compile(r"^\d+(\.\d+)?f$")


class ScriptTests(unittest.TestCase):
    def test_every_event_is_timed_in_frames(self):
        files = sorted(DIR.glob("*.txt")) + sorted((DIR / "flow").glob("*.txt"))
        self.assertTrue(files)
        for f in files:
            for no, raw in enumerate(f.read_text("utf-8").splitlines(), 1):
                words = raw.split("#")[0].split()
                if not words:
                    continue
                cmd, n = words[0], {"press": 3, "stick": 4, "touch": 4}.get(words[0])
                self.assertIsNotNone(n, f"{f.name}:{no}: unknown command")
                at, dur, rest = words[n - 1], words[n], words[n + 1 :]
                self.assertRegex(at, TIME, f"{f.name}:{no}")
                self.assertRegex(dur, TIME, f"{f.name}:{no}")
                if rest:
                    self.assertEqual(rest[0], "every", f"{f.name}:{no}")
                    self.assertEqual(rest[2], "until", f"{f.name}:{no}")
                    self.assertRegex(rest[1], TIME, f"{f.name}:{no}")
                    self.assertRegex(rest[3], TIME, f"{f.name}:{no}")

    def test_flows_wait_for_places_and_play_existing_parts(self):
        """A flow is a `3ds-run --control` file: `watch`/`waitmem WORD VALUE TIMEOUT quit`/`press`/`stick`/`wait`/`play FILE`/`gate FILE CONDS`/`steer ...`/`clear`, run from the repository root."""
        root = DIR.parent.parent
        flows = sorted((DIR / "flow").glob("*.flow"))
        self.assertTrue(flows)
        ref = r"(0x[0-9a-fA-F]+|\*0x[0-9a-fA-F]+(\+0x[0-9a-fA-F]+)?|\*\*0x[0-9a-fA-F]+(\+0x[0-9a-fA-F]+){2})"  # a word, *pointer+offset, or **pointer+offset+offset
        word = re.compile(rf"^{ref}$")
        cond = rf"^{ref}(==|!=|<f|>f|<|>)(0x[0-9a-fA-F]+|-?\d+(\.\d+)?)$"
        for f in flows:
            waited = 0
            for no, raw in enumerate(f.read_text("utf-8").splitlines(), 1):
                w = raw.split("#")[0].split()
                if not w:
                    continue
                where = f"{f.name}:{no}"
                if w[0] == "watch":
                    self.assertEqual(len(w), 2, where)
                    self.assertRegex(w[1], word, where)
                elif w[0] == "waitmem":
                    self.assertEqual(len(w), 5, where)
                    self.assertRegex(w[1], word, where)
                    self.assertRegex(w[2], r"^(0x[0-9a-fA-F]+|\d+)$", where)
                    self.assertRegex(w[3], TIME, where)
                    self.assertEqual(w[4], "quit", where)  # a flow that loses its place must end, not press on
                    waited += 1
                elif w[0] == "play":
                    self.assertEqual(len(w), 2, where)
                    self.assertGreater(waited, 0, f"{where}: play before the first waitmem")
                    self.assertTrue((root / w[1]).is_file(), f"{where}: {w[1]} does not exist")
                elif w[0] in ("press", "stick", "wait"):  # live input from now: press KEY DURATION, stick X Y DURATION, wait TIME (all in frames)
                    self.assertEqual(len(w), {"press": 3, "stick": 4, "wait": 2}[w[0]], where)
                    self.assertRegex(w[-1], TIME, where)
                    self.assertGreater(waited, 0, f"{where}: input before the first waitmem")
                elif w[0] == "clear":
                    self.assertEqual(len(w), 1, where)
                    self.assertGreater(waited, 0, f"{where}: clear before the first waitmem")
                elif w[0] == "gate":  # gate FILE WORD<op>VALUE ...: a script played only while the words hold
                    self.assertGreater(len(w), 2, where)
                    self.assertTrue((root / w[1]).is_file(), f"{where}: {w[1]} does not exist")
                    for c in w[2:]:
                        self.assertRegex(c, cond, where)
                elif w[0] == "steer":  # steer XWORD ZWORD TX TZ RADIUS TIMEOUT M0 M1 M2 M3 [WORD==VALUE ...] [while WORD==VALUE ...]
                    self.assertGreater(len(w), 11, where)
                    self.assertRegex(w[1], word, where)
                    self.assertRegex(w[2], word, where)
                    for n in w[3:6] + w[7:11]:
                        self.assertRegex(n, r"^-?\d+(\.\d+)?$", where)
                    self.assertRegex(w[6], TIME, where)
                    for c in w[11:]:
                        self.assertTrue(c in ("while", "quit") or re.match(cond, c), f"{where}: {c}")
                else:
                    self.fail(f"{where}: unknown flow command {w[0]}")
            self.assertGreater(waited, 1, f.name)


if __name__ == "__main__":
    unittest.main()
