# toa-recomp

to-recomp/toa-recomp

Static recompilation of Tales of the Abyss (PlayStation 2 2005, Nintendo 3DS 2011). One repository, two CPU targets: R5900 (through `ps2recomp`) and ARM11. The game is prepared once from your own dump, then runs without it. Known dumps and their status: `dumps.toml`. Per-platform findings and the order of work: `docs/platforms.md`. Decisions: `docs/adr/`.

Status: both ports reach the title screen and the first rooms from a prepared build; `toa-prepare` builds either from your own image. See `docs/platforms.md` (findings per milestone) and `docs/PREPARE.md` (what you need, how it works, limits).

## Build it from your own image

```
python3 tools/toa_prepare.py "Tales of the Abyss (USA).iso" --data ~/toa-ps2 --toolkit TOOLKIT
python3 tools/toa_prepare.py "Tales of the Abyss (USA).3ds" --data ~/toa-3ds --toolkit TOOLKIT
```

One entry point for PlayStation 2 (`.iso`) and a decrypted Nintendo 3DS image (`.3ds`/`.cci`); the release is recognised from the image. You need Python 3.11+, CMake and a C++17 compiler (and SDL development files for a window). Nothing is downloaded or distributed: the translated game is made on your machine. The launcher runs the same thing (`packaging/recomplauncher.json`). Details, exit codes, limits (Windows was not run by hand): `docs/PREPARE.md`; the decision: `docs/adr/0002-prepare-python-system-toolchain.md`.

## Tools

- `tools/dump_identify.py dumps.toml <file-or-folder>...`: reads a PS2 disc image (boot executable, disc version) or a 3DS cartridge image (NCSD/NCCH, encryption flag, ExeFS), hashes it and matches it against `dumps.toml`. Read-only; never decrypts. `python3 -m pytest tests`.
- `tools/toa_prepare.py`, `tools/toa_image.py`, `tools/make_toolkit.py`, `packaging/`: the prepare flow above; `tools/make_toolkit.py` copies the tracked runtime sources (`ps2recomp`, `tools/arm11`) into a `toolkit/` folder.
- `scripts/ps2-scratch.sh RELEASE ISO [--work DIR]`: scratch test build of `ps2-us` / `ps2-jp` from your disc image into `/var/tmp` (uses `ps2recomp/scripts/scratch-build.sh`; per-game facts in `config/RELEASE.toml`, converted by `tools/ps2_config.py`). `python3 -m pytest tests`.

Not affiliated with or endorsed by Bandai Namco Entertainment, Sony Interactive Entertainment, Nintendo or any game publisher or developer. This project contains no game files; you bring your own copy of the game.

## AI assistance

This project is developed with the help of AI coding assistants (large language models). A large part of the code, tests, documentation and issues is written by AI agents; the maintainer directs the work and reviews it. The result can still contain mistakes: check what matters to you before relying on it. Generated code is under the same licence as the rest of the repository.

License: GPL v3 (`LICENSE`). Contributions: `CONTRIBUTING.md`.
