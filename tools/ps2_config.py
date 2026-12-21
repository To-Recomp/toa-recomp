#!/usr/bin/env python3
"""Turn a release's `config/ps2-*.toml` into the line format `ps2-gen --config` reads (see ps2recomp's README).

    ps2_config.py config/ps2-us.toml [out.cfg]

Prints to stdout without `out.cfg`. Only the facts ps2-gen needs are passed on (executable, overlays); the rest of the TOML
(release id, serial, notes) stays here.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path


def to_cfg(data: dict) -> str:
    exe = data.get("executable", {}).get("path")
    if not exe:
        raise ValueError("no [executable] path")
    lines = [f"# generated from the release config {data.get('release', '?')}", f"exe {exe}"]
    seen = set()
    for ov in data.get("overlay", []):
        name, path = ov.get("name"), ov.get("path")
        if not name or not path or any(c.isspace() for c in name + path):
            raise ValueError(f"bad overlay entry: {ov}")
        if name in seen:
            raise ValueError(f"duplicate overlay {name}")
        seen.add(name)
        lines.append(f"overlay {name} {path}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        text = to_cfg(tomllib.loads(Path(argv[1]).read_text(encoding="utf-8")))
    except (OSError, ValueError, tomllib.TOMLDecodeError) as e:
        print(f"{argv[1]}: {e}", file=sys.stderr)
        return 1
    if len(argv) == 3:
        Path(argv[2]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
