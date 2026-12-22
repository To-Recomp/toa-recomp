"""A stand-in for `cmake` in the toa-prepare tests: records its arguments and produces the files the real build would.

Behaviour switches (environment): FAKE_NO_SDL (the cache says SDL is not found), FAKE_NO_COMPILER (configure fails the way
CMake does without a compiler), FAKE_FAIL_BUILD (the build fails), FAKE_CANCEL_FILE (the build creates this file, then
waits, as a long compile a user cancels)."""
import json
import os
import sys
import time
from pathlib import Path

log = Path(os.environ["FAKE_LOG"])
args = sys.argv[1:]
with log.open("a") as f:
    f.write(json.dumps(args) + "\n")
exe = ".exe" if os.name == "nt" else ""


def opt(name):
    return args[args.index(name) + 1]


if "--build" in args:
    bdir = Path(opt("--build"))
    target = opt("--target")
    if os.environ.get("FAKE_CANCEL_FILE"):
        Path(os.environ["FAKE_CANCEL_FILE"]).write_text("")
        time.sleep(60)
    print("[1/2] Building CXX object a.o")
    print("[2/2] Linking CXX executable " + target)
    if os.environ.get("FAKE_FAIL_BUILD"):
        print("error: something went wrong in a.cpp")
        sys.exit(1)
    where = bdir / "gen" if target == "game_run" else bdir
    where.mkdir(parents=True, exist_ok=True)
    (where / (target + exe)).write_text("binary of " + target)
    sys.exit(0)

bdir = Path(opt("-B"))
if os.environ.get("FAKE_NO_COMPILER"):
    print("CMake Error: No CMAKE_CXX_COMPILER could be found.")
    sys.exit(1)
bdir.mkdir(parents=True, exist_ok=True)
sdl = "SDL2_DIR:PATH=SDL2_DIR-NOTFOUND" if os.environ.get("FAKE_NO_SDL") else "SDL2_DIR:PATH=/usr/lib/cmake/SDL2"
sdl3 = "SDL3_DIR:PATH=SDL3_DIR-NOTFOUND" if os.environ.get("FAKE_NO_SDL") else "SDL3_DIR:PATH=/usr/lib/cmake/SDL3"
(bdir / "CMakeCache.txt").write_text(sdl + "\n" + sdl3 + "\n")
