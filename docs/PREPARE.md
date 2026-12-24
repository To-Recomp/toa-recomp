# Prepare: from your game image to a playable build

`toa-prepare` (`tools/toa_prepare.py`, entry points `packaging/toa-prepare` and `toa-prepare.cmd`) builds Tales of the Abyss **on your computer, once, from your own game image**. Nothing derived from a game is distributed: the translated C++ and the compiled game are made here and stay in your instance folder. The result runs without the original image.

Same design as `tos-recomp` (`docs/PREPARE.md` there: stages, progress protocol, exit codes, resume) and `top-recomp` (`top prepare`: Python entry point, system CMake and compiler for the PlayStation targets). What differs is written under "Decisions".

## What you need

| | PlayStation 2 (`ps2-us`, `ps2-jp`) | Nintendo 3DS (`3ds-us`, `3ds-jp`, `3ds-eu`) |
| --- | --- | --- |
| Image | a plain `.iso` (4 GB), Redump retail, or the USA undub (`UNDUB v2.5`) | a **decrypted** `.3ds` / `.cci` (2 GiB) |
| Python | 3.11 or later | 3.11 or later |
| Build tools | CMake 3.20+, a C++17 compiler (GCC, Clang, MSVC, LLVM-MinGW); Ninja is used when present | the same |
| Window and sound | SDL2 development files (`libsdl2-dev`), or `--sdl fetch` (downloads SDL2 2.32.8 once) | SDL3 development files (window, sound, OpenGL renderer), or `--sdl fetch` (downloads SDL3 3.4.22 once) |
| OS | Linux; Windows (see Limits) | Linux; Windows (see Limits) |
| Disk | image size + about 1.5 GB (`--link`: about 1.5 GB) | about 1.7 GB + about 1 GB |
| Time | about 3 minutes with 4 jobs (16-thread desktop) | about 2 minutes with 2 jobs |

The sources of the runtimes (`ps2recomp`, `tools/arm11`) are the **toolkit**: a release carries them in `toolkit/` (made by `tools/make_toolkit.py`, tracked files only); from a checkout use `--toolkit DIR` or have `ps2recomp` and `tools` next to this repository.

Not read, and refused with a message: **CHD** (convert on your machine: `chdman extractdvd -i game.chd -o game.iso`), archives (`.zip`, `.7z`: unpack first), `.cia`, `.3dsx`, `.cxi`, a PS1 or PSP disc, a 3DS image whose executable partition is **encrypted** (this repository has no decryption code and never will: decrypt your own cartridge dump with a third-party tool on your own machine), and any image whose SHA-1 is not in `dumps.toml` (a patched or trimmed image would translate other code). `common` (the collection's C++ library) is not used: it reads GameCube/PS2 discs and CRI archives, not NCSD or CHD, and the PS2 and 3DS code generators read the image themselves.

## Use

```
toa-prepare IMAGE --data DIR [--release ps2-us|ps2-jp|3ds-us|3ds-jp|3ds-eu] [--jobs N] [--resume] [--link]
            [--sdl system|fetch|off] [--opt -O1] [--clean] [--cancel-file F] [--toolkit DIR]
toa-prepare --data DIR --resume          rebuild from the files kept in DIR (no image needed)
toa-prepare --data DIR --check           exit 0 if DIR is up to date, 10 if not (one `check STAGE up-to-date|stale` line each)
```

The release is **detected from the image** (SHA-1 against `dumps.toml`); `--release` only checks the answer. `--jobs` defaults to `min(cores, free memory / 1.5 GB)`. `--link` (PS2) links the image into the instance instead of copying 4 GB: the game then depends on your file (a hard link survives deleting the original on the same volume, a symbolic link does not). `--clean` deletes `generated/` and `build/` after success (a later `--resume` regenerates from `game/`). `--sdl off` builds a runner without a window (tests, servers); the default needs SDL and stops with the way out when it is missing. `--ps2-gen`, `--arm11-gen`, `--cmake`, `--cxx`, `--dumps`, `--config-dir` are development overrides.

Start the prepared game with `packaging/toa-start` (the launcher does, with `RECOMPLAUNCHER_DATA`): it reads `DIR/prepare.json`, whose `run` says which runner and which arguments, relative to `DIR`. Anything after it goes to the runner.

## Stages

| # | Stage | What it does |
| --- | --- | --- |
| 1 | `verify` | looks at the image (refusals above, from the header, before reading 4 GB), SHA-1 against `dumps.toml`: `release` line, `warn` when the release is not one tested through this program |
| 2 | `extract` | PS2: the disc image (copy, or link) as `game/disc.iso` and the boot executable (`game/SLUS_213.86`) read from it. 3DS: partition 0 (the game, without the 2 GiB padding and the update partition) as `game/title.cxi`. Written under `.partial` names and renamed |
| 3 | `generator` | builds `ps2-gen` / `arm11-gen` from the toolkit |
| 4 | `generate` | PS2: `ps2-gen - generated --iso game/disc.iso --config build/work/ps2.cfg` (executable and the four overlays read from the disc, the config converted from `config/ps2-*.toml`). 3DS: `arm11-gen game/title.cxi generated` (it decompresses `.code`); the SHA-256 of the decompressed `.code` named by `config/3ds-*.toml` must be the one the program file carries |
| 5 | `compile` | builds the runner with the toolkit's runtime and the generated code (`game_run` / `3ds-run`) into `bin/` |
| 6 | `finalize` | `saves/`, `prepare.json` (`run`, versions), `prepared.ok` (the launcher's `done` file, written last) |

Why the PS2 image is kept whole: the runner reads the disc by sector at run time (the game streams its `.CVM` archives, movies included), so the image *is* the data it needs; there is no smaller set of files to extract.

### Resume, idempotence, cancel

Each stage records `input`, a hash of what its result depends on (image SHA-1 and path/size/time, `dumps.toml`, the release config, a fingerprint of the toolkit sources, the compiler selection, `--sdl`, `--opt`; each stage's hash includes its predecessors'). `--resume` skips a stage whose input is unchanged and whose output exists; without it every stage runs again (CMake builds stay incremental). A failed run keeps the finished stages. `--check` evaluates the same rule without running anything. SIGINT/SIGTERM or `--cancel-file F` (must not exist at start) stop within 100 ms: the child process group is killed, the state becomes `cancelled`, `--resume` runs the interrupted stage again. A second run on the same `--data` is refused (exit 9, a lock file).

### Progress protocol (stdout)

The launcher's: `protocol 1 toa-prepare VERSION`, `stage-start ID I/N TITLE`, `stage-progress ID DONE/TOTAL TEXT`, `stage-end ID ok|skipped|failed|cancelled SECONDS`, `progress FRACTION TEXT`, `warn TEXT`, `release ID STATUS TITLE`, `result ready|failed|cancelled CODE TEXT`. Everything else goes to `logs/prepare.log`. A release whose `dumps.toml` status is not `alpha` or better is announced `unsupported` after a `warn`, so the launcher asks before going on.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | prepared (or up to date) |
| 1 | unexpected error |
| 2 | bad usage; a rebuild without image when the kept files are missing; the cancel file exists |
| 3 | image refused: unknown dump (message gives SHA-1 and size), encrypted 3DS, CHD, wrong kind, `--release` mismatch |
| 4 | not enough free disk space (message gives need and available) |
| 5 | configuring or building failed (message: last lines; the log has everything) |
| 6 | the code generator failed, or it translated another program than expected |
| 7 | CMake, a C++ compiler or SDL missing (the message says what to install), toolkit missing |
| 8 | extraction failed (read error, not an ELF, short read) |
| 9 | another `toa-prepare` is working on the same `--data` |
| 10 | `--check` only: stale |
| 130 | cancelled |

## The instance folder

```
DIR/
  prepare.json     state (ready | preparing | failed | cancelled), release, per-stage input/seconds, run, versions
  prepared.ok      written last; the launcher's `done` file
  game/            KEPT. PS2: disc.iso, SLUS_213.86. 3DS: title.cxi. A rebuild starts here.
  generated/       cache, deletable: the translation of your executable (about 40 MB of C++ for the PS2 game)
  build/           cache, deletable: generator build, runtime objects, scratch files
  bin/game_run | 3ds-run
  saves/           PS2: card0.ps2 (memory card image). 3DS: the save-data folder
  logs/prepare.log
```

## Decisions

- **Python, not C++ like `tos-prepare`.** The collection's other PlayStation/PSP/3DS-adjacent preparers (`top-recomp`) are Python, `toa-recomp` already holds Python tools (`dump_identify.py`, `ps2_config.py`) and its tests, and the part that does the work is `ps2-gen` / `arm11-gen` and CMake, which Python only drives. `tos-prepare` is C++ because it links `common` and ships one self-contained executable; neither applies here. The cost: the player needs Python 3.11+ (`toa-prepare.cmd` calls `py -3`; a frozen executable or an embedded interpreter in the release is possible later, nothing in the code depends on it).
- **The compiler is the player's own (option ii), not a bundled Zig (option i).** `tos-prepare` carries a pinned Zig (`zig c++`, libc++) so a player installs nothing. That is the better end state, but here it means building the runtime libraries, SDL and `ps2-gen`/`arm11-gen` with Zig and a second build system around CMake; it is **not done**. Following `top-recomp` for the PlayStation targets, `toa-prepare` drives CMake with whatever C++17 compiler the machine has and says exactly what to install when something is missing (exit 7). The seams for option (i) exist: `--cmake`, `--cxx`, the generator commands and `toolkit/`. Nothing is downloaded at any time, except `--sdl fetch` (PS2, SDL2 source from GitHub, on request).
- **No generated code and no extracted data in this repository or in a release.** Both the translation and the runner are made here from your image; the repository holds only config (names, hashes), tools and tests.
- **3DS partition 0 as `title.cxi`.** `3ds-run` and `arm11-gen` accept a plain NCCH; the update partition of the JP Rev 1 dump and the cartridge padding are not needed, which saves 0.4 GB on the US image.

## Limits

- **Windows** (`docs/platforms.md`, M15 and M18-win): all five releases (`ps2-us`/undub, `ps2-jp`, `3ds-us`, `3ds-eu`, `3ds-jp`) were prepared on a Windows 11 machine with **CMake 4.5 + Ninja 1.13 + LLVM-MinGW 20261215 (clang++, UCRT)** and Python 3.12, `--sdl fetch --cxx clang++`; the 3DS games were played in an SDL3 window on OpenGL (save and continue), PS2 US and undub saved and continued headless. What a player needs on Windows: Python 3.11+, CMake 3.20+, **either** Visual Studio Build Tools with the C++ workload (MSVC: compiles the generated code of synthetic games in CI, not tried on a real game) **or** Ninja with LLVM-MinGW (the tried combination); `scripts/windows/setup-toolchain.ps1` downloads the second one into a folder without installing anything. Disk: image size + about 1.5 GB (PS2, `--link`) or 2.7 GB (3DS); 3DS compile about 2 minutes, PS2 about 10 on 4 cores. Sound output, a gamepad and MSVC on a real game were not verified.
- **Not bundled**: CMake, a compiler, SDL, Python. A release archive (not made here) must carry `toolkit/`, `tools/`, `config/`, `dumps.toml`, `packaging/` contents at its root.
- `status` in `dumps.toml` is `alpha` for `ps2-us` (retail and undub), `ps2-jp`, `3ds-us`, `3ds-jp` and `3ds-eu`: prepared from the owner's image and run to the title screen (`docs/platforms.md`, "Prepare findings" and M15).
- `--sdl fetch` needs network and CMake's FetchContent; the SDL3 of the 3DS runner must be installed.
- Audio, controller and window of the prepared runners were not tried by this work (headless runs only): see `docs/platforms.md`.
