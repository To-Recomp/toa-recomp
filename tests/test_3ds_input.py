"""config/3ds-input scripts: same grammar as `3ds-run --script`, and timed in frames (a wall-clock script does not replay on a loaded host)."""
import re
import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "config" / "3ds-input"
TIME = re.compile(r"^\d+(\.\d+)?f$")


class ScriptTests(unittest.TestCase):
    def test_every_event_is_timed_in_frames(self):
        files = sorted(DIR.glob("*.txt"))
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


if __name__ == "__main__":
    unittest.main()
