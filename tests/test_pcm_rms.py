"""tools/pcm_rms.py: block levels of a PCM recording and the silent-recording verdict."""
import array
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pcm_rms  # noqa: E402


def tone(seconds, amp, rate=100, channels=2):
    return array.array("h", [int(amp * math.sin(2 * math.pi * 5 * i / rate)) for i in range(int(seconds * rate)) for _ in range(channels)])


def test_levels_per_block_of_a_tone_followed_by_silence():
    rows = pcm_rms.levels(tone(2, 10000) + array.array("h", [0] * 200 * 1), rate=100, channels=2, block=1.0)
    assert len(rows) == 3
    assert rows[0][1] == pytest.approx(10000 / math.sqrt(2), rel=0.02) and rows[0][2] <= 10000
    assert rows[2][1] == 0


def test_a_silent_file_exits_nonzero(tmp_path):
    f = tmp_path / "a.raw"
    f.write_bytes(bytes(4 * 100 * 2))
    assert pcm_rms.main([str(f), "--rate", "100"]) == 1
    f.write_bytes(tone(1, 5000).tobytes())
    assert pcm_rms.main([str(f), "--rate", "100"]) == 0


