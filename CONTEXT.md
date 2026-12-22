# Tales of the Abyss recomp

## Language

- **Release**: one platform and one region (`ps2-jp`, `ps2-us`, `3ds-jp`, `3ds-us`, `3ds-eu`); the unit the launcher installs. Listed in `dumps.toml`.
- **Dump**: a file the player owns that holds a release: `retail` (Redump verified, or the library's own unverified copy for 3DS) or `undub` (a fan-patched image of a retail one).
- **Port**: the 3DS game (2011) is a port of the PS2 game (2005) by Namco Tales Studio with a new engine front end, new CPU (ARM11), new GPU (PICA200) and extra content. They share story and data design, not code. Treat each as its own program.
- **Revision**: the Japanese 3DS game exists as launch dump and `Rev 1`; same title id, different build (`Rev 1` also carries a title-update NCCH, partition 1). Both belong to `3ds-jp`.
- **Undub**: the PS2 USA image rebuilt with the Japanese voices and data (`UNDUB v2.5`). Same executable as the retail USA disc is *not* guaranteed: compare by hash.
- **CVM**: CRI ROFS container (`TO7*.CVM`) that holds the PS2 game's data; read from the player's disc, never committed.
- **NCSD / NCCH / ExeFS / RomFS**: 3DS cartridge container, content partition, executable file system (`.code`, banner, icon, logo) and read-only data file system.
- **Executable kind**: plain ELF (PS2, `SLPS_255.86` / `SLUS_213.86`) or plain NCCH with `NoCrypto` (3DS).

- **Instance**: the player's folder (`--data`) that `toa-prepare` fills for one platform: the kept game files (`game/`), the translation (`generated/`, deletable), the runner (`bin/`), saves, `prepare.json`.
- **Toolkit**: the sources of the runtimes (`ps2recomp`, `tools/arm11`) that `toa-prepare` builds the game with; ours, nothing game-derived.

## Rules

- Nothing derived from a game is committed: no ROM, no executable, no disassembly, no extracted data. Hashes in `dumps.toml` are the only game-related facts.
- No decryption code or keys (collection rule). A 3DS image whose NCCH is encrypted is refused by `prepare` with a message naming what to supply (decrypted content, produced with third-party tools on the player's machine). Every 3DS image in the owner's library is already decrypted.
- Per-game facts (entry points, hooks, overlays) live in `config/`; the CPU front ends and runtimes live in `ps2recomp` and the collection's tools, and stay game-agnostic.
