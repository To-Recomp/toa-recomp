#!/usr/bin/env python3
"""Level of a raw PCM recording (`parec --format=s16le`), in blocks: how loud a game was on the sound card's monitor.

    tools/pcm_rms.py FILE.raw [--rate 44100] [--channels 2] [--block 1.0]

Prints one line per block (second, RMS, peak, both of 32768) and a summary line (blocks, blocks above the noise floor of 8, mean and
maximum RMS). The exit status is 1 when the whole recording is silent (every sample within the floor), so a script can fail a run that played nothing.
"""
import argparse
import array
import math
import sys

FLOOR = 8


def levels(samples, rate=44100, channels=2, block=1.0):
    """[(start seconds, rms, peak)] of consecutive blocks of interleaved 16-bit samples (the last partial block counts)."""
    n = max(1, int(rate * block)) * channels
    out = []
    for at in range(0, len(samples), n):
        part = samples[at:at + n]
        if not part:
            break
        peak = max(abs(v) for v in part)
        rms = math.sqrt(sum(v * v for v in part) / len(part))
        out.append((at / channels / rate, rms, peak))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file"), p.add_argument("--rate", type=int, default=44100), p.add_argument("--channels", type=int, default=2), p.add_argument("--block", type=float, default=1.0)
    a = p.parse_args(argv)
    data = array.array("h")
    with open(a.file, "rb") as f:
        raw = f.read()
    data.frombytes(raw[: len(raw) // 2 * 2])
    if sys.byteorder == "big":
        data.byteswap()
    rows = levels(data, a.rate, a.channels, a.block)
    for t, rms, peak in rows:
        print(f"{t:7.1f} s  rms {rms:8.1f}  peak {peak:5d}")
    loud = [r for r in rows if r[1] > FLOOR]
    mean = sum(r[1] for r in rows) / len(rows) if rows else 0.0
    print(f"blocks {len(rows)}, above the floor {len(loud)}, mean rms {mean:.1f}, max rms {max((r[1] for r in rows), default=0.0):.1f}")
    return 0 if loud else 1


if __name__ == "__main__":
    raise SystemExit(main())
