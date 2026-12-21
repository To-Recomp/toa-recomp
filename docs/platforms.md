# Platforms and findings

Inventory of the owner's library (`/mnt/library/games/Tales of/Abyss/`), checked with `tools/dump_identify.py`. Hashes: `dumps.toml`.

| Release | Input | Verified against | CPU | Executable on disc |
| --- | --- | --- | --- | --- |
| `ps2-jp` | `.iso` (DVD), 4 357 816 320 B | Redump | R5900 | `SLPS_255.86`, plain ELF, `VER = 1.05` |
| `ps2-us` | `.iso`, 4 048 191 488 B | Redump | R5900 | `SLUS_213.86`, plain ELF, `VER = 1.00` |
| `ps2-us` (undub) | `.iso`, 4 436 121 600 B (`UNDUB v2.5`) | none (fan patch of the retail USA disc) | R5900 | `SLUS_213.86`, plain ELF, byte-different from the retail one |
| `3ds-jp` | `.3ds`, 2 GiB; launch and `Rev 1` | none | ARM11 | ExeFS `.code`, LZ11-compressed, plain NCCH |
| `3ds-us` | `.3ds`, 2 GiB | none | ARM11 | same |
| `3ds-eu` | `.cci`, 2 GiB | none | ARM11 | same |

The library also keeps the CHD of each PS2 disc and the undub's `CompileISO` delta tool; neither is used. A fan "E-Und" patch folder holds no executable.

## PS2

Common to the three executables (checked with `ps2-analyze info|functions|sdk`):

- ELF32 little-endian MIPS, entry `0x00100008`, flags `0x20924000`, one big RWX segment from `0x00100000` plus four zero-file-size `.bss` views.
- JP: 9781 functions, 721 490 instructions reached, 231 jump tables resolved, 9 unresolved indirect jumps, 0 invalid words reached. US and undub: 9729 functions, 716 094 instructions, 230 tables, 9 unresolved, 0 invalid. SDK evidence: 12 cdvd functions named, libc/fileio/iopheap/loadfile found by library string only.
- `ps2-gen` translates the US executable (36 MB of C++, instruction histogram printed); not yet compiled or run.
- Data: `TO7ROOT/NPC/BTL/EV/MAP/FIELD/SE/BGM/MOV.CVM` (CRI container; format not yet read) and IOP modules `SDM.IRX`, `PFM.IRX`, `CEI.IRX`, `IRXARC.BIN`, `IOPRP300.IMG`.
- The undub keeps the USA executable layout (same segment sizes) but not its bytes; it carries Japanese data in the CVMs.

## 3DS

All six images are NCSD, executable NCCH `NoCrypto` set (decrypted); application name `TOA`.

| Image | Product code | Title id | `.code` | RomFS |
| --- | --- | --- | --- | --- |
| JP | `CTR-P-AABJ` | `000400000004a700` | 2 309 164 B | 1 823 715 328 B |
| JP Rev 1 | `CTR-P-AABJ` | `000400000004a700` | 2 309 164 B | 1 823 715 328 B (+ title-update NCCH `000500000004a700` in partition 1) |
| US | `CTR-P-AABE` | `0004000000061300` | 2 317 524 B | 1 655 689 216 B |
| EU | `CTR-P-AABP` | `000400000005d700` | 2 317 524 B | 1 655 689 216 B |

`.code` is compressed (ExHeader flag), the first thing to undo in `prepare`. [INFERENCE: US and EU share the `.code` size, so the executable is likely the same build; not compared byte-for-byte.]

## Order of work

1. PS2 US (`ps2-us`): compile the generated code against `ps2rt`, run `game_run` to the first SIF call, then the game's IOP modules and CVM protocol on the host (see `ps2recomp`'s "Limits"). Reference: PCSX2.
2. PS2 JP (`ps2-jp`) and the undub: the same pipeline with per-release addresses in `config/`.
3. 3DS: ARM11 front end in the collection's tools, `.code` decompression, SVC and service HLE, PICA200. Reference: Citra/Lime3DS.

## Not started

No recompiled program has run. `prepare`, the runtime wiring and the 3DS front end do not exist.
