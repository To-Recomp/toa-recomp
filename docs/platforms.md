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
- `ps2-gen` translates each executable with its four overlays (`config/ps2-*.toml`): US and undub 10 072 functions, JP 10 200; about 1.3 M instructions, 41 MB of C++ in 134 files.
- Overlays: `TO7ROOT.CVM` holds `OV_PDVD_{BTL,FIELD,SFD,SKIT}[_US].OVL` (`MWo3` header, all loaded at one address: `0x64b880` US/undub, `0x64e000` JP). The JP disc also carries debug/language variants (`OV_D_*`, `OV_FR_*`, ...); `config/ps2-jp.toml` uses the `OV_PDVD_*` set. The `field` overlay yields only 186 functions for 117 k instructions [INFERENCE: tables of pointers the analysis does not follow; will show as `not the start of a recompiled function` when reached].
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

`.code` is compressed (ExHeader flag, backward LZ77); `arm11-analyze` (collection `tools/arm11`) reads the plain NCSD -> NCCH -> ExeFS path, decompresses it and checks the length against the ExHeader pages. The ExeFS SHA-256 of `.code` matches in all four images.

### ARM11 front end (`arm11-analyze`, tools PR #7)

Only plain NCCH is read; every image is decrypted already. Executable partition 0 of each image; the Rev 1 title-update NCCH (partition 1) is not read.

| | JP | JP Rev 1 | US | EU |
| --- | --- | --- | --- | --- |
| Program id | `000400000004a700` | same | `0004000000061300` | `000400000005d700` |
| ExHeader text / ro / data (bytes) | `0x3337f8` / `0x95c10` / `0x4f304` | same | `0x3332e0` / `0x9abe4` / `0x4f378` | same as US |
| Pages (text / ro / data), bss | 820 / 150 / 80, `0xa9f9c` | same | 820 / 155 / 80, `0xa9ba8` | same as US |
| Segment addresses | `0x100000` / `0x434000` / `0x4ca000` | same | `0x100000` / `0x434000` / `0x4cf000` | same as US |
| `.code` decompressed | 4 300 800 B | same | 4 321 280 B | same |
| `.code` SHA-256, stored | `7f4b40e6884e1b2f8ed727fe907f9a4758eeefc27b8fd93363767f0c04f17163` | same | `c632e688f89d4e51b685099a860e472e78daff265adab49953f9d1d0b9bfec4b` | same as US |
| `.code` SHA-256, decompressed | `df8ede0975526502b797721a526e03d978ed1d6c36473879b1046999083861c9` | same | `3a18a207070c5eb507d0ef137e48f3f5f3a1d4511d249e577aa5d969279660a1` | same as US |

Comparison by hash: **JP and JP Rev 1 have the identical `.code`** (stored and decompressed), and **US and EU have the identical `.code`**; JP differs from US/EU. The code is the same across Rev 1 and across regions of one build; what changes is data (RomFS, the title update).

Function discovery (`arm11-analyze functions`, under 0.3 s per image; JP Rev 1 gives the JP numbers and EU the US numbers):

| | JP / JP Rev 1 | US / EU |
| --- | --- | --- |
| Functions | 13 075 (all ARM) | 13 131 (all ARM) |
| by origin: entry / call / literal pool / data pointer / prologue scan | 1 / 7568 / 517 / 2468 / 2521 | 1 / 7589 / 517 / 2509 / 2515 |
| Speculative guesses refused (literal pool / data pointer / prologue) | 3 / 76 / 37 | 0 / 74 / 22 |
| Instructions reached | 739 951 (0 Thumb) | 744 653 (0 Thumb) |
| Executable segment (3 358 720 B) reached | 88.1 % | 88.7 % |
| Pool and table words recognised | 38 705 | 39 013 |
| Jump tables resolved (entries) | 350 (4429) | 351 (4442) |
| Unresolved indirect jumps | 18 | 19 |
| Indirect branches through a loaded pointer (tail calls, dispatch) | 273 | 269 |
| Indirect calls (`blx Rm`) | 3171 | 3169 |
| Path ends without a valid continuation | 9 | 9 |
| of which undecodable word reached | 1 | 1 |
| of which data after a direct call (calls that do not return) | 8 | 8 |
| SVC sites / distinct numbers | 645 / 44 | 643 / 41 |
| CP15 forms reached | TLS read `mrc p15,0,Rt,c13,c0,3` (475 sites), `mcr p15,0,Rt,c7,c10,4` (65), `mcr p15,0,Rt,c7,c10,5` (4) | same, 476 TLS reads |

What remains, precisely:

- The one undecodable word (US `0x423648`, JP `0x423b40`) is the fall-through after a thunk (`push {r0,r1}; bl; pop {r0,r1}; nop`) into data; the few data words after it decode as instructions (a handful of the SVC numbers above come from them).
- The eight data-after-call stops are calls to two functions that do not return (seven to `0x318608` in US, one to `0x4130c4`) followed by inline data.
- The unresolved indirect jumps (checked in US) are in replicated library routines (three copies at `0x110xxx`, `0x116xxx`, `0x11dxxx`: `add pc,Rn,Rm`, `movle pc,Rn` over PC-relative tables) and register-indexed pointer tables (`ldr r1,[r4,r1,lsl #2]; ...; bx r1`).
- The code is ARM only: no Thumb function is found by any rule. About 11 to 12 % of the executable segment is not reached as instructions: strings and tables inside text, and unreferenced leaf functions.

## M1 findings (PS2, `ps2-us`, JP and undub)

Build: `toa-recomp/scripts/ps2-scratch.sh ps2-us ISO --work /var/tmp/toa-ps2-us` (config to `ps2-gen`, project, `game_run`), 62 to 100 s with `nice -n 19 ionice -c3`, `-j4`, 16-core host. Run: `game_run WORK/gen/SLUS_213.86 --iso ISO --headless --timeout 40 --iop-log --screenshot 38 out.png`.

Observed, in order (US retail; JP and undub identical up to the last line, same code path):

1. The first run faulted at `0x5c9000`: the static-constructor table lies past the code the entry point reaches. Fixed in `ps2recomp` analysis (+282 functions).
2. Start-up reaches `nuIrxLoadModules`: `IOPRP300.IMG` reset, then `sio2man`, `mtapman`, `padman`, `mcman`, `mcserv` (native), `libsd`, `cri_adxi`, `sdrdrv`, `modhsyn`, `modmidi`, `modsein` run on the IOP CPU emulation; pad opens; `sceSifAllocIopHeap`; `TO7ROOT/BGM/BTL/EV/FIELD/MAP/MOV/NPC/SE.CVM` opened through the CD service (CVM table reads); AFS tables loaded ("SYS AFS PT load end").
3. "SE system exec": the game checks 512 KiB of free IOP memory (fixed in the IOP heap), loads `CEI.IRX`, `PFM.IRX`, `SDM.IRX` from the disc (Namco's sound/command modules, run on the IOP CPU), reads `SE/nts_SeDataTable.sdt` and `SE/sys.se2`, DMAs 2.07 MB to SPU2 core 0, exchanges CEI commands with the IOP.
4. **Furthest state: the main thread sleeps in a poll loop waiting for sound slot 0 (`sys.se2`) to reach "loaded"; the slot stays at state 10 because bit 3 of the status word the IOP sends in command 3 (every 4 ms) is never set. No GS draw beyond the boot register writes (one primitive, VRAM all zero), screenshot black. No title screen: verdict not green; no state was reached by poke.**

Blockers, in order of likelihood: (a) the CEI/SDM modules never set the slot status bit (the `sys.se2` bank is uploaded to the SPU2 but not acknowledged; cause not found); (b) the ADX driver's stream thread dies on the IOP (`exception 4`, load through a garbage vtable pointer) after `sceSifCallRpc`/`sceSifBindRpc` imports of `cri_adxi`/`sdrdrv` (IOP-to-EE RPC, not implemented in `ps2recomp`) [INFERENCE: related to (a) or not]; (c) the `field` overlay's function coverage.

Generic `ps2recomp` fixes found by this run (commit `5b15e4d`, with tests): constructor tables past the reached code; IOP heap start; `sceSifSetSreg` from the EE to modules; `sceSifSendCmdIntr`; interrupt handlers that fire while every thread waits ran with `gp = 0` (the game's timer handler then read unmapped memory, which starved its periodic update thread to about 2 Hz).

Confirmed by the user: nothing. Verified by me: the observations above, on the Redump USA ISO, the Redump JP ISO and the undub ISO (40 s runs, headless). Never tested: audio output, controller, the SDL window, any run longer than 40 s, the 3DS releases.

## Order of work

1. PS2 US (`ps2-us`): find why the CEI sound slot never completes (see M1 findings), then the first GS draw. Reference: PCSX2.
2. PS2 JP (`ps2-jp`) and the undub: the same pipeline with per-release addresses in `config/`.
3. 3DS: ARM11 front end done (`tools/arm11`, `.code` decompression, decoder, function discovery); next, code generation, SVC and service HLE, PICA200. Reference: Citra/Lime3DS.

## Not started

No recompiled program has run. `prepare` and the runtime wiring do not exist; for the 3DS the front end exists (decoder, discovery) but code generation and the runtime do not.
