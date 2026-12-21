# 0001: two ports in one repository; PS2 first

Status: accepted (M0)

## Context

The owner's library holds Tales of the Abyss on PlayStation 2 (Japan/Asia, USA, plus a USA undub) and Nintendo 3DS (Japan launch and Rev 1, USA, Europe). The PS2 game is an R5900 ELF; the 3DS game is an ARM11 `.code` in a plain (unencrypted) NCCH. `ps2recomp` already decodes, discovers and translates R5900 executables and has an EE kernel, IOP/SIF services, a GS rasterizer and VU1 (see its README). Nothing in the collection handles ARM11 or the PICA200.

## Decision

1. One game repository, `toa-recomp`, one `[[release]]` per platform and region in `dumps.toml`. Shared pieces (disc reading, hashing, overlay) come from `common` and `overlay`.
2. PS2 first. The three executables (JP, US, undub) analyse cleanly with `ps2-analyze` (9.7-9.8k functions, 0 invalid words reached, 9 unresolved indirect jumps each) and `ps2-gen` translates them, so M1 is a boot-to-first-SIF-call run through `game_run`, then the game's IOP modules and CVM file protocol.
3. 3DS second. The ARM11 front end (ARMv6K + VFPv2, Thumb interworking) is project-agnostic and lives in the collection's tools, not here; it should share its ARM and Thumb decoder with the ARM7TDMI front end Phantasia's GBA port needs. Needed on top: `.code` LZ11 decompression, SVC/service HLE, PICA200 command lists, and RomFS reading.
4. Input is plain only. Plain ELF on PS2; plain NCCH (`NoCrypto`) on 3DS. `dump_identify.py` reports the flag and never decrypts.
5. Each region/platform ships on its own once green; the catalog entry flips per platform.

## Consequences

- PS2 work needs no new CPU tool, only ps2recomp's missing services (see its README, "Limits").
- Revisions and the undub are told apart by hash, not by filename. A runtime fact that differs between JP and US (addresses) goes into `config/<release>.toml`.
