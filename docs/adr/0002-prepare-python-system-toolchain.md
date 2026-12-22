# 0002: `toa-prepare` is a Python tool that drives the player's own CMake and compiler

Status: accepted (P1)

## Context

The game must be translated and compiled on the player's machine from the player's image; nothing derived from a game is distributed. `tos-recomp` solves it with a C++ `tos-prepare` linked with `common`, a pinned Zig as the compiler and a payload of prebuilt runtime libraries. `top-recomp` solves it for its PlayStation and PSP targets with a Python `top prepare` that drives CMake and a system compiler. `toa-recomp` has Python tools and tests already, and two runtimes with different build systems around the same CMake: `ps2recomp` (`ps2-gen` plus `game_run`) and `tools/arm11` (`arm11-gen` plus a generated `3ds-run` project).

## Decision

1. One entry point, `toa-prepare` (Python 3.11+, standard library only), for both platforms; the release is detected from the image by SHA-1 against `dumps.toml`, per-release facts stay in `config/<release>.toml`.
2. The compiler is the player's own, found by CMake; a missing CMake, compiler or SDL is reported with what to install (exit 7). Bundling Zig (the `tos-recomp` way) is not done: it needs the runtime libraries, SDL and both generators built with Zig and shipped as a payload, a separate piece of release engineering. The seams exist (`--cmake`, `--cxx`, the generator overrides, a `toolkit/` folder of sources made by `tools/make_toolkit.py`).
3. The runtimes read the image at run time (`game_run --iso`, `3ds-run IMAGE`), so the instance keeps what they read: the PS2 disc image (copy or link) and the 3DS game partition as a stand-alone `.cxi`. The player's image is not needed afterwards.
4. `common` is not used: it does not read NCSD or CHD, and extraction of what the PS2 runner needs is the whole image.
5. The launcher contract is `tos-prepare`'s: `progress`, `stage-*`, `warn`, `release` and `result` lines on stdout, `keeps_copy`, a `done` file written last, `toa-start` reading `prepare.json`.

## Consequences

- A player needs Python, CMake and a C++17 compiler (and SDL development files for a window); `docs/PREPARE.md` lists them per platform.
- The 3DS runtime is POSIX only (`tools/arm11` README), so 3DS prepare refuses Windows.
- Moving to a bundled toolchain later changes `find_tools` and the release packaging, not the stages or the launcher manifest.
