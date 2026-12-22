#!/usr/bin/env python3
"""Assemble the toolkit `toa-prepare` builds the game with: the sources of the PS2 and ARM11 runtimes, nothing else.

    make_toolkit.py --ps2recomp DIR --tools DIR --out DIR

`--ps2recomp` is a checkout of To-Recomp/ps2recomp, `--tools` one of To-Recomp/tools (its `arm11/` is used). Only the files
git tracks are copied (no build folders, no local files), into `OUT/ps2recomp` and `OUT/arm11`, and `OUT/toolkit.json`
records the commits. The toolkit is our code, GPL v3; it holds nothing derived from a game. A release carries it as
`toolkit/` next to `toa-prepare`.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def git(repo: Path, *a: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"make_toolkit: git {' '.join(a)} in {repo}: {r.stderr.strip()}")
    return r.stdout


def copy_tracked(repo: Path, sub: str, dest: Path) -> int:
    base = sub.strip("/")
    names = git(repo, "ls-files", "-z", "--", base or ".").split("\0")
    n = 0
    for name in filter(None, names):
        if name.startswith(".github/"):
            continue
        rel = Path(name).relative_to(base) if base else Path(name)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / name, target)
        n += 1
    return n


def head(repo: Path) -> dict:
    return {
        "commit": git(repo, "rev-parse", "HEAD").strip(),
        "dirty": bool(git(repo, "status", "--porcelain", "--untracked-files=no").strip()),
    }


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--ps2recomp", required=True, type=Path)
    p.add_argument("--tools", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    if a.out.exists() and any(a.out.iterdir()):
        raise SystemExit(f"make_toolkit: {a.out} is not empty")
    a.out.mkdir(parents=True, exist_ok=True)
    meta = {"format": 1, "ps2recomp": head(a.ps2recomp), "tools": head(a.tools)}
    n1 = copy_tracked(a.ps2recomp, "", a.out / "ps2recomp")
    n2 = copy_tracked(a.tools, "arm11", a.out / "arm11")
    (a.out / "toolkit.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"toolkit: {n1} files of ps2recomp, {n2} files of arm11 in {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
