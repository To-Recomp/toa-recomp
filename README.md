# toa-recomp

to-recomp/toa-recomp

Static recompilation of Tales of the Abyss (PlayStation 2 2005, Nintendo 3DS 2011). One repository, two CPU targets: R5900 (through `ps2recomp`) and ARM11. The game is prepared once from your own dump, then runs without it. Known dumps and their status: `dumps.toml`. Per-platform findings and the order of work: `docs/platforms.md`. Decisions: `docs/adr/`.

Status: M1 in progress. The PS2 releases translate, compile and boot to the sound-engine load (black screen); see `docs/platforms.md`.

## Tools

- `tools/dump_identify.py dumps.toml <file-or-folder>...`: reads a PS2 disc image (boot executable, disc version) or a 3DS cartridge image (NCSD/NCCH, encryption flag, ExeFS), hashes it and matches it against `dumps.toml`. Read-only; never decrypts. `python3 -m pytest tests`.
- `scripts/ps2-scratch.sh RELEASE ISO [--work DIR]`: scratch test build of `ps2-us` / `ps2-jp` from your disc image into `/var/tmp` (uses `ps2recomp/scripts/scratch-build.sh`; per-game facts in `config/RELEASE.toml`, converted by `tools/ps2_config.py`). `python3 -m pytest tests`.

Not affiliated with or endorsed by Bandai Namco Entertainment, Sony Interactive Entertainment, Nintendo or any game publisher or developer. This project contains no game files; you bring your own copy of the game.

## AI assistance

This project is developed with the help of AI coding assistants (large language models). A large part of the code, tests, documentation and issues is written by AI agents; the maintainer directs the work and reviews it. The result can still contain mistakes: check what matters to you before relying on it. Generated code is under the same licence as the rest of the repository.

License: GPL v3 (`LICENSE`). Contributions: `CONTRIBUTING.md`.
