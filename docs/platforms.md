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

### 3DS service HLE (`tools/arm11` `ctrhle`, tools PR #9)

Run: `arm11-gen IMAGE OUT`, build the generated project (about 90 s, `-j2`, `nice`), `3ds-run IMAGE --lenient --timeout 10 --save-dir DIR`. US and EU run the same generated build (identical `.code`); JP its own. Function discovery gained a call-free *leaf scan*: US 13 131 to 13 931 functions (705 leaf-scan), the three named leaf functions (`0x317c00`, `0x318ccc`, `0x3e9aa4`) are found.

Requested, in order of first request (US = EU = JP, names and ids identical, counts for US in a 10 s run):

1. `srv:` RegisterClient, EnableNotification, GetServiceHandle (14 calls, names: `APT:U`, `fs:USER`, `gsp::Gpu`, `hid:USER`, `cfg:u`, `dsp::DSP`)
2. `APT:U` GetLockHandle, Initialize (app id 0x300), Enable, NotifyToWait, GlanceParameter, ReceiveParameter (Wakeup; the applet reaches "running"), AppletUtility 7 and 4 (x3, undocumented)
3. `fs:USER` Initialize, OpenFileDirectly (SelfNCCH RomFS, x2), file Read (x27, level 3 header and tables, then data), Close, OpenArchive 0x9 (SDMC: answered media not found; the title goes on)
4. `gsp::Gpu` AcquireRight, RegisterInterruptRelayQueue, TriggerCmdReqQueue (x29), FlushDataCache, SetLcdForceBlack; `hid:USER` GetIPCHandles; `cfg:u` GetConfigInfoBlk2 (block `0x00050005` and one more)
5. `dsp::DSP` LoadComponent (0x34bb6 bytes), RegisterInterruptEvents (interrupt 2, channel 2), GetSemaphoreEventHandle, SetSemaphoreMask, WriteProcessPipe (pipe 2, 4 zero bytes = initialize), SetSemaphore, ReadPipeIfPossible, ConvertProcessAddressFromDspDram (x30), GetHeadphoneStatus

Furthest state (verified by me, US/EU/JP): the title submits 29 GX commands (10 ProcessCommandList, 9 DisplayTransfer, 10 FlushCacheRegions) and sets top and bottom framebuffers (top `0x1f300000`/`0x1f346500`, bottom `0x1f080000`/`0x1f0b8400`, format 0x321/0x301); after the DSP audio pipe handshake no further GX command and no new service request comes in 10 to 20 s: the main thread polls an address arbiter while two threads sleep-poll at 1 ms (an audio/DSP wait, cause not established). No window, nothing is drawn.

What it needs next: the PICA200 command list interpreter (ProcessCommandList, memory fill, display transfer to the VRAM framebuffers), the DSP structures (frame counter and source status) that the audio threads poll, and a decision about APT AppletUtility 4/7 (undocumented, answered zero).

Confirmed by the user: nothing. Verified by me: the lists above (US, EU with the US build, JP), `ctest` 20/20 in the tools worktree. Never tested: any run over 20 s, saving (no FormatSaveData request seen), input.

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

## M2 findings (PS2, `ps2-us` only)

Causes found, all generic and fixed in `ps2recomp` (PR `toa-m2-sound-gs`, tests included):

1. **Sound slot 0 never loaded**: CEI's 4 ms timer calls `SetupHardTimer(id, 1, 0, prescale 1)`; the IOP kernel refused prescale 1, so CEI's callback thread never woke, PFM never advanced its jobs (state 1 to 2) and SDM never set bit 3 of the status word (slot loaded). The IOP modules are real code on the IOP CPU, nothing was HLE'd wrongly except that call.
2. **EE spun forever inside the GS DMA interrupt handler**: `GIF_STAT` read 0. Sony's graphics library masks PATH3 (VIF1 `MSKPATH3`) and waits for `M3P`, then starts PATH3 and waits for `FQC != 0`. Both are modelled now.
3. **`not the start of a recompiled function` at 0x102848**: the overlay calls an executable leaf nothing in the executable calls; `ps2-gen` now seeds the executable's analysis with the overlays' direct call targets.

Observed (US retail, 40 to 120 s headless runs): boot, sound engine load (cmd 3 status now carries bit 3), "load disc.txd", the first game GS frame: the "Notice: Checking memory card (PS2) in MEMORY CARD slot 1" window (screenshot checked by me, not committed). With the default blank memory card image the game stays in that notice, polling `mcGetInfo` which answers "no format" (-2) forever; the game does not offer a format prompt [INFERENCE: the real mcserv answers differently or the game needs another reply; not found]. With a pre-formatted image (`--memcard`, formatted by `MemCard::format`, scratch tool, not committed) the game continues: memory card check, sound setup, overlay load (`ov total bin 268800`), `music MAIN pause fin`, then a black frame; it ran 120 s without stopping, so the next stage (presumably the SFD movie overlay and IPU decode, being worked on separately) is unverified.

Open: the ADX stream thread (`CRI_ADX_Driver`, thread of prio 39) still dies sometimes with `exception 4` at 0x932ac (timing dependent: seen in about half of the runs). Cause narrowed: the vtable call at 0x93294 returns with `s0` (callee-saved) changed to 0xa2410 by code in `Sound_Device_Library` at 0x74a34 (libsd, a restore from a stack slot), so the loop reads a garbage object. Suspect the IOP thread switch/context save of a thread preempted inside that routine [INFERENCE]. `sceSifCallRpc`/`sceSifBindRpc` are imported by `cri_adxi`/`sdrdrv` but no call to them was observed (the import note prints at link time), so they were not implemented; the EE side registers no server that an IOP client could reach [INFERENCE]. The field overlay under-coverage was not reached. JP and undub were not re-run after these fixes.

Confirmed by the user: nothing. Verified by me: the items above on the USA ISO; ps2recomp ctest 13/13 passed. Never tested: JP, undub, audio, controller, SDL window, runs over 120 s.

## M3 findings (PS2, `ps2-us` only)

Generic fixes in `ps2recomp` (branch `toa-m3-boot`, tests included):

1. **Blank memory card**: libmc reads `formatted` from the XMCSERV end parameter; our `mcGetInfo` also answered result -2 for every call after the first, and the game's card state machine only sets its "info valid" flag on a result of 0, so the "Checking memory card" notice never ended. XMCSERV now answers 0 with `formatted = 0` (the old MCSERV numbering keeps -2). With a blank image the game proceeds like with a formatted one (it offers no format prompt at boot).
2. **ADX stream thread `exception 4`**: two IOP kernel bugs. (a) A load in flight when an interrupt was taken landed in the handler's first instruction, so the handler returned into the thread's code on the interrupt stack (`ra`/`sp` of the thread). (b) Timed wake-ups ran while the thread had interrupts off. Eight consecutive runs after the fix: no exception (before: about half).
3. **Leaf routines**: a frameless function of more than 256 instructions known only from a `lui/addiu` constant was not an entry point (`call to 0x0011bee0, which is not the start of a recompiled function`); window now 1024.
4. **DECI2**: the SDK's tty driver loops on `Deci2Call(Poll)` until its handler sees write and write-done; the loop never ended after the title map load. Sockets now complete their sends.

5. **Opening movie never started**: the engine's worker threads (one per frame phase) are suspended by their creator right after start, and the per-frame code wakes one only when `ResumeThread` returns the thread id, as the BIOS does (`SuspendThread`/`ResumeThread` answer the thread id, -1 on failure). Our kernel answered 0, so the thread that runs Sofdec's server (`mwPlyExecServer`) was never woken, the handle stayed in state 1 and no movie read was issued. Fixed with a test.
6. **IPU channel 4 progress**: the Sofdec decoder saves and restores channel 4's MADR/QWC/TADR/CHCR mid-tag and works out from them how much of the stream the IPU has not read; with the channel showing its real progress (main `62d1f81`) the movie decodes (about 570 CSC and 350 000 BDEC in 60 s, 0 decode errors).

Observed (US retail, headless, screenshots checked by me): `AS_001.sfd` decodes and plays (character shots, letterboxed); the picture shows interlace combing (field lines), and it runs slower than real time. At 230 s it was still in the movie; no title screen or menu frame yet.

Confirmed by the user: nothing. Verified by me: the items above on the USA Redump ISO (headless runs; ps2recomp unit tests for these items pass, full ctest not run). Never tested: JP, undub, audio, controller, SDL window, a title screen or menu frame (none observed).

## M4 findings (3DS, `3ds-us` only, `tools/arm11` PR #15)

Observed (US cartridge, generated with `--track-pc`, `-O0`, `3ds-run --lenient`, screenshots looked at by me, none committed):

- Logos, then the opening movie (Moflex video, y2r 512x240 frames, about 28 fps now, was 13); `--press START` during the movie reaches the title (New Game / Continue / Config) at 45 to 75 s; the title then stays stable (200 s checked). Bottom screen stays black at the title: 0.0 % non-black pixels, no draw targets the bottom framebuffer in this phase (not investigated further).
- **Exit 139 found**: at `--timeout` the thread dump read the `Cpu` of threads that had ended (freed). Fixed, test `arm11_host_thread_gone`.
- **Guest faults (write at 0x1 or 0xc0, thread 13 or 16)**: one cause, an allocation that returns null. The game's 6 MB expanded heap (in linear memory) is full (1517 blocks, 13 of 184 832 B, 5 of 512 KiB, about 400 of 1544/1800 B) and the caller writes through the null result. The failing thread is the movie demuxer (Moflex "ReadEp" parser, 64 KiB reads from RomFS); it hits this at movie frame about 500 (about 16 s of video) in most runs and not in some, so it is timing dependent. The DSP source it feeds (source 1) keeps a queue that grows from 7 to 170 buffers in 16 s: the game hands over about 31 buffers/s, the model plays about 20/s. Cause of the difference not found (candidates: DSP model status semantics when a source runs dry, audio clock). With `--press START` at 15 s or later and the priority-aware scheduler the title was reached in the runs made (1 of 1 at 15 s, 3 of 3 at 20 s); the no-press run still faults in 3 of 4 runs.
- Scheduling: threads now run by kernel priority (equal priorities take turns); GetThreadPriority/SetThreadPriority exist.
- Speed: the software renderer was 75 % of the CPU time of the movie (fragment stage, texture decode). Texture units and combiner stages are decoded once per triangle, unused attributes are not interpolated, large triangles are shaded in row bands on up to 4 threads: 13.6 to 20-28 conversions per second.
- New Game (A on the title) loads and plays another movie before any menu; not seen past it. Save data: three `OpenArchive SaveData` at boot (answered "not formatted"), no `FormatSaveData` seen before the movie.
- EU shares the US `.code`; JP is a separate build. Neither was run (no budget left).

Never tested: JP, EU, name entry or any in-game screen, FormatSaveData flow, audio output.

## M4 findings (PS2, `ps2-us`; JP partly)

Generic fixes in `ps2recomp` (PR #12, tests included):

1. **Movie picture**: the "interlace combing" was not interlace. BDEC delivered the six blocks in coding order; hardware (and PCSX2) gives luma as a 16x16 raster, field-interleaved when DT is set. Sofdec's motion compensation reads that raster, so every macroblock showed as 8-pixel stripes. The GS output (INT with frame reading, full 448-line frame) was already right; no change there.
2. **Movie speed**: Sofdec polls the scratchpad DMA's STR bit for every block it moves. STR cleared only at the kernel's next device tick (and after the GS had drawn the GIF queue); scratchpad DMA now completes when started and only GIF-feeding channels wait for the GS. The opening movie (about 150 s) now plays at about real time (it took more than 260 s).
3. **IPU ECD**: after a decoding command SCD is a `00 00 01` start code (sequence end code included), ECD a non-zero non-start-code value (PCSX2). ECD for `0xB7` made Sofdec log a decode error at the end of the movie.

Observed (US retail, headless, screenshots checked by me): the movie is clean (character shots, ship, clouds) and ends by itself at about 167 s; START via `--press start 45 0.3` skips it. Then `Main Setup`, `setup mapfile name -> [map/title.pkb]`, `sound_setup_map(-1)`, three CD reads, and the main thread spins forever in a search of the resource tree (`npc/luk01.npc`, root of the tree at `0x5e5400`). **No title screen or menu frame (black screen); nothing reached by poke.** JP: the same sequence (`title.pkb`, `sound_setup_map`) in a 225 s run, main thread running; undub: not run.

Cause of the hang: found in M6 below (a `ps2-gen` bug, not timing and not the script data). What this section recorded (a float 0.0 stored through a script-variable reference into the resource tree, `f_00224364`) was the symptom.

Confirmed by the user: nothing. Verified by me: the items above on the USA Redump ISO and (JP, partly) the JP ISO, headless; ps2recomp unit tests for these items pass and the PR's Linux and Windows MSVC CI were green (I did not run the full ctest locally). Never tested: the undub, audio, controller, SDL window.

## M5 findings (3DS, `tools/arm11` PR #16)

Observed (US cartridge; `3ds-run --lenient`, generated with default `-O1` and no `--track-pc`; screenshots looked at by me, none committed):

- **Audio queue growth and the movie-demuxer heap exhaustion: fixed.** The DSP model had three faults, all against what the title does: a play position that came with an embedded buffer rewound the buffer being played (the source played four times what it was handed while the queue kept growing); buffers were played in order of arrival, not of id (the title hands the embedded buffer and the four slots over in different frames and tracks its queue by ids: an id it does not know means "everything queued is finished", after which it hands over more and more); an empty source stayed enabled. The deeper cause of the stalls that start the runaway: the GPU model draws a command list under the lock all services share and the sending thread kept the application core, so the audio frames and the title's audio thread waited 100-200 ms at a time. The DSP now has its own lock and the core is free during `SendSyncRequest`. Result: 332 s without input, the opening movie plays scene after scene, no guest fault, source queue 5 buffers, rate 1.467 for the whole run (before: queue 7 to 170 in 16 s, fault at 16-25 s in 3 of 4 runs).
- **Bottom screen**: not a rendering fault. Every frame the title draws the parchment background and then an opaque black quad (vertex alpha 255 written by the game) over it; the parchment shows up as soon as the game state changes (after New Game, at the first caption screen, the bottom screen is the parchment, later with an "Open Menu" button). At the title the black cover is the game's own doing; why (design, or a fade that waits for something) is not known.
- **New Game** (A at the title, about 30 s after START): the prologue movie plays to its end without a fault (it faulted at about 20 s before), then a caption screen ("Baticul, the Capital of Light ...", text readable), then after two more A presses the field state: the bottom screen shows the parchment and "Open Menu"; the **top screen stays black** from there (checked for 100 s). The GPU model logs no unimplemented feature in that state (715 000 draws, 532 M vertices but only 257 000 triangles reach the rasterizer): next blocker, not investigated.
- **Save data**: `OpenArchive SaveData` x3 at boot (answered "not formatted"); `FormatSaveData` or any save file request was never seen up to the field state, so no save flow was added.
- **EU** (`--rom` of the EU cartridge, the US build, same `.code` hash): title (New Game / Continue / Config) at 45 s with START at 14 s, no fault in 50 s. **JP** (separate build, generated and compiled once): the opening movie plays (45 s screenshot looked at), no fault in 50 s; the title was not reached in that window (START at 14 s did not skip the movie; not repeated).

Never tested: JP beyond 50 s, anything past the field state, audio output (still no sink), the save flow, a test for the application core being free during a service call (no blocking service to drive it).

## M6 findings (PS2: root cause of the post-movie hang, first title screen)

**Root cause (found with a store watch, fixed in `ps2recomp` PR #14, test `e2e` routine `t_below`)**: `ps2-gen` emitted the instructions of a routine in address order and began executing at the lowest one. When the code reached from an entry includes code at a *lower* address (the analysis had cut the script interpreter's very large function into several parts; the part entered at `0x224364` contains code from `0x21e604`, reached through a backward branch), the routine started in the middle of that code instead of at its entry. The interpreter then ran an opcode's tail (store of the result through `*[sp+1968]`) without its head, and wrote through a stale stack slot: a pointer left there by earlier calls (the container at `0x5e5400`). That is where the "script variable reference to `npc/motion.pkf`" came from; no race, no wrong script value, no kernel or FPU difference. The PS1 and PSP generators already jumped to the entry in this case; the PS2 one did not. Found by watching the container's words (a temporary store hook in `Memory::wr` with the call chain of the writer and the interpreter frame), then watching the stack slot: no write to it in the failing call. The FPU instructions in the function (`lwc1`, `cvt.w.s`, `mfc1`, `mtc1`, `cvt.s.w`, `swc1`) were read against the EE semantics (`runtime/include/ps2rt/fpu.hpp`) and nothing wrong was found; no FPU test was added. Any PS2 program generated before the fix can contain such routines; regenerate.

Observed (headless, screenshots looked at by me, none committed):

| Release | Furthest state |
| --- | --- |
| `ps2-us` retail | opening movie, START (or its end), `Main Setup`, `map/title.pkb`, then **the title screen**: "TALES OF THE ABYSS", NEW GAME / CONTINUE / CONFIG, copyright line, the room with the globe behind; the GS draws about 100 000 primitives/s there. Some background geometry shows black triangular patches (texture or GS draw issue, not investigated). With the A button (`--press cross`) NEW GAME goes `map/_custom.pkb`, then `map/cap_i06_05.pkb` (first map), black screen, then it stops (below). |
| `ps2-jp` retail | the same title screen (logo, menu, copyright), checked at about 100 s. |
| `ps2-us` undub | boots and plays the movie, `map/title.pkb` reached (215 s run, machine loaded: still black); in another run START moved on to NEW GAME, `_custom`, `cap_i06_05`, then the failure below. The title picture was not observed. |

Timing: the title appears 95 to 130 s after the start on an idle machine and later under load (the three runs differ by up to a minute); input in a run is by wall-clock time, so a START press meant for the movie can land on the title and select NEW GAME. A run is not deterministic: the kernel clock is the host clock, and the IOP, GS and IPU run on their own host threads.

**Next blocker (New Game)**: the first scene starts a second movie (the `sfd` overlay is loaded). Sofdec logs `ADXMSG:DEC ERROR(FF000F40): unknown picture sutructure(0x0)` and `slice_start_code(0x000001b3) out of range(0x0)`, and the program then runs into the end of the `sfd` overlay's code (`0x686f40`, an error report that normally never returns: `execution runs off the recompiled code`). Before it the log shows `[hw] DMA channel 1 stopped by a bus error: VIF1: unknown VIF code` (once), and IPU channel 4 chain tags that hold garbage: `qwc 514, addr 0x02020202` (a tag made of `0x02` bytes), or `TADR 0x015d1ec0` restored with `QWC 0` and `CHCR 0x30000105` for a new stream with a tag at that address that does not hold a tag; also channel 3 (from IPU) requests of 400 KB to 1 MB into the scratchpad or a few bytes below the end of RAM, which fail the whole transfer with a bus error (a real transfer would move what fits). In one run (no trace) the same step ended instead in the scenario analyser: `SCENANA: ERROR` (opcode outside the 236-entry table `0x576780`, indexed by `word - 1005`) followed by the script VM's stack overflow `break 0` at `0x228920`. [INFERENCE: a data race or memory corruption around this scene's setup, not the first movie's decoding: the first movie decodes cleanly for 150 s. Not tracked down.]

Confirmed by the user: nothing. Verified by me: the items above, US retail, JP retail and undub ISOs, headless; `ps2recomp` ctest on `main` after the fix: 37 of 37 passed (full run, once). Never tested: audio output, controller, the SDL window, CONTINUE, anything past the first map load, a run with a window.

## M7 findings (3DS, `tools/arm11` PR #17)

**The black top screen was two faults, both in the model; the field renders now.** Found with per-reason GPU counters (exit summary and every screenshot print `gpu fate`; `--gpu-draws`, `--gpu-dump-dir`, `--trap-invalid`, `--peek *ADDR+OFF` are in the tools README).

1. **`cfg:u` block `0x00050005` is the stereo display settings** (3dbrew "Config Savegame": 32 bytes of floats, screen height 46.08 mm at +0xC), not the sound output mode (that is `0x00070001`). The title builds its stereo camera from it and divides by the height; with 4 zero bytes every vertex of a 3D scene had a NaN y: of 194 M triangles in a field run 194 M were "non-finite" (the earlier "715k draws, 257k triangles" was this). Found by tracing the NaN to the uniform upload, then the first invalid VFP operation (`0x3db850`, the stereo camera) back to the block.
2. **Stale render-target cache.** The GPU model kept the decoded colour and depth buffers between command lists and wrote them back; the title clears depth with a GX memory fill between two draws of the same scene, so the next draw ran against the old depth (it showed only where it was nearer: straight-edged slivers) and the stale copy overwrote the cleared memory. Fills, transfers, copies and DMA now drop an overlapping cached target. Found by dumping the render target after every draw of a frame (the first pass of a frame was a complete bedroom, the second a wedge).

Observed (US, screenshots looked at by me): after New Game, prologue movie, caption, the field state shows Luke in his bedroom on the top screen (3D, textured, lit); the title also draws a 3D background now. Frames take about 100-150 ms in the software renderer (about 70 draws, 1-2 M fragments per frame), so the game runs at 7-10 fps; timing of presses shifts accordingly (New Game at about 100 s, caption at about 200 s, bedroom at about 330 s with A presses every 15 s). Some later screenshots are black (fades/transitions; not followed).

**Bottom screen at the title is the game's own doing.** Every frame draws four things on the bottom target: a clear, a brown quad (0.49, 0.35, 0.20, alpha 1), the parchment texture, then an untextured quad with vertex colour (0, 0, 0, 255/255) blended source-alpha, i.e. opaque black over everything, nothing after it. The vertex attributes arrive as bytes (255) that the vertex shader scales by 1/255; the blend, texenv and attribute decode are the same code that draws the parchment correctly. After New Game the black quad is no longer issued (clear, brown, parchment only). So the black is a cover the game draws deliberately in the title/movie states (whether a real console shows the same cannot be checked here; no reference emulator available) [INFERENCE: intended].

**JP** (own build, `--press start` every 8 s from 14 s): movie, prologue movie and the caption screen (Japanese and English text) by 150 s, no fault; the field was not waited for. EU shares the US build.

New feature note: the field draws ask for **fog** (`not implemented: fog`, about 4.4 M fragments in 150 s JP); fragment lighting and procedural textures were not asked for in these runs.

Next blockers: the black frames after the bedroom (a fade or a wait: not investigated; the main thread waits on the render thread's GX calls, threads show no deadlock), fog, speed of the software renderer (the game is paced by it), **controls in the field not tried** (`--press` D-pad/A exists; hid circle pad data is neutral, no touch data) and audio output (still no sink).

Confirmed by the user: nothing. Verified by me: the above on US and JP, `ctest` subsets (hle, pica, invalid_op) and CI of PR #17. Never tested: walking, EU separately, saving.

## M8 findings (3DS, `tools/arm11` PRs #18 and #19)

Implemented (tests in the PRs): `hid:USER` shared memory per 3dbrew (pad, circle pad with the key bits 28-31, touch, accelerometer and gyroscope rings, five events, gyroscope coefficient and calibration); `3ds-run --stick/--touch` scripts and `--window` (SDL3: two screens, keyboard, game controller by button position, mouse touch; a controller never moves a pointer); GPU **fog** (linear and table, depth map output, Z flip); a DSP **audio mix** (PCM8, PCM16, ADPCM, linear resampling, stereo, mix 0 front gains) with `--wav FILE` and an SDL3 audio stream.

Found and fixed with the new tools:

- **Black and garbage frames: int64 overflow in the rasterizer.** A triangle with a vertex near w = 0 reaches coordinates of 1e12 pixels; the 28.4 fixed point edge functions overflowed (undefined behaviour), coverage was garbage and, with the new span loop, writes went out of the target (SIGSEGV within 20 s of a run). Triangles are now clipped to a guard band. This is also the likeliest cause of the black frames and the black wedge seen after the bedroom (the wedge was seen once, before the fix; the black frames did not come back in 780 s afterwards: [INFERENCE] that this was the cause).
- **Stall after the bedroom scene (solved in M9 below; this is what was seen then).** Draws stop for good at about 330-400 s (counters identical afterwards, bedroom frame frozen, bottom screen "Open Menu"). Thread 7 (priority 0x18, created for processor 1) spins in a walk of a singly linked job list (`0x410660`: `r1 = [r1+0x14]` until 0) whose last node points to itself, i.e. a job was queued twice; r0 = r1 = the node, registers unchanged over several samples. First suspicion was that the system core thread starved its consumer on our single application core: threads for processor >= 1 now run beside the application core (test `arm11_host_syscore`), but the same stall happened afterwards, so that was not (the only) cause. Not found: who queues the node twice (candidates: a service answering differently from the console, an ordering assumption about the other thread, an instruction semantic).
- **Scenes seen** (screenshots looked at, none committed): bedroom top screen from several camera angles with fog haze in the windows, Luke standing; bottom screen parchment with the "Open Menu" button once the field state is reached. Nothing past the bedroom: no walking, so touch and circle pad are untested against the game, and the title never asked for `FormatSaveData`, a save write or any save file (only `OpenArchive SaveData` x4, answered not formatted).
- **Audio** (780 s run with `--wav`): 780 s of 32 728 Hz stereo, peak 22 380 of 32 767, RMS 988, 28 % of the 160-sample frames non-silent; measured only (levels and silence share), whether it sounds right was not judged. Filters, reverb/delay mixes and rear channels are not modelled.
- **Speed**: `bench_pica` (synthetic 400x240 textured, fogged, blended quads, 30 draws): old rasterizer 34-39 ns per fragment, new 22-25 ns (random triangles: 43.9 -> 26.5 ns); output byte-identical on random scenes except one byte differing by 1 (log2 rounding). In the game the GPU model still took about 57 % of the wall time (176 s of draws in 330 s, then 328 s of 420 s): fps was not measured before/after on identical input (runs are timed by wall clock and the machine was shared); the draw rate in the bedroom scene stayed about 6-8 draws-lists/s.

Confirmed by the user: nothing. Verified by me: ctest subsets (hle, pica, dsp, frontend, window, audio, host) and CI of PRs #18 and #19. Never tested: a real window and sound device (only the SDL dummy drivers), a gamepad, walking, saving, EU/JP with these changes.

## M9 findings (3DS, `tools/arm11` PR #20: root cause of the field stall)

**The stall was the DSP model losing the "current buffer id changed" notification, not a kernel or atomic-instruction fault.**

How it was found: `--watch` on the enqueue routine (`0x4105b0`, the entry of the list append at `0x4105b8`), on the pop of the message rings (`0x40bb98`) and on the routine that completes queued nodes (`0x4230b4`), with the thread, arguments and link register of every call, in runs that stalled at 560, 700 and 900 s.

- The spinning list is not a job queue: it is the per-voice queue of wave buffers of the title's audio library (24 voices = the DSP's 24 sources; nodes of 24 bytes, a ring of five per voice, tag in a halfword of the node, state byte 1 waiting, 2 playing, 3 done). The audio thread (priority 0x18, processor 1) appends a node (tag = the buffer id it gives the DSP) and, on every audio interrupt, reads the DSP source status and, when `current buffer id changed` is set, completes every node before the one with that id (it unlinks them, frees the four queue slots, sets state 3). The producer hands out the next ring node whenever one is free.
- In the stall the last completions were tags 0x21, 0x22, 0x23 for both voices, then the status for 0x24 never produced a completion while the producer queued eight more nodes: the ring came round to a node still linked (appended a second time as the tail, then `node->next = node`) and the next append walked the self-loop. At that moment the DSP had played everything (`waiting 0`, all buffers finished): the notifications had gone by unseen.
- Why they went by: one host thread kept the 60 Hz display clock and the audio clock. The display interrupt takes the lock of the GPU model, which is held for a whole command list (about 0.1 s in the field scene); the audio frames due meanwhile were then made up one after the other. The title's audio thread sees one status per interrupt and the status of each frame overwrote the previous one, whose one-frame flag was therefore lost. On the console the thread keeps up with every 4.9 ms frame, so the flag is always read. Measured with the display and audio clocks on one thread and the notification rule below in place: the title had finished a frame of its own after only 71 000 of 164 000 audio frames, and 10 900 notifications were kept for it.

Fixed in `tools/arm11` (tests in the PR): the notification stays in the status until the application has finished a frame of its own (its frame counter moved) and then names the buffer playing at that moment (`arm11_dsp`); the display and audio clocks are two threads and an audio clock more than 8 frames behind goes on from now instead of making the frames up. Either change alone removed the stall in these runs.

Kernel primitives compared with 3dbrew and the kernel's documented behaviour (the question was whether a primitive made a job queue twice): **WaitSynchronization** woke every waiter and the first host thread to take the lock won (the kernel gives an object to the waiter of the highest priority, equal priorities in arrival order); **ArbitrateAddress** signal woke in arrival order; `ReleaseSemaphore` past the maximum answered `0xD8E007ED` (it is `0xE0E01BFD`, out of range). All three fixed, test `arm11_host_wake_order` (fails on the old kernel for the arbiter; the semaphore case depends on host timing there). Not changed, checked by reading: mutex ownership and recursion, release of a mutex when its thread ends, semaphore counts, `ArbitrateAddress` decrement-and-wait against the guest's LDREX/STREX (atomic with the signal under the kernel lock), event one-shot/sticky/pulse. **LDREX/STREX** stay a host compare-and-swap (a store of the same value between the pair goes unnoticed); no exclusive access was involved in this stall, so no monitor was written. Preemption points (every 16 384 function entries and backward branches) were not shown to matter here.

Observed (US, `3ds-run --lenient`, default `-O1`, scripted input, screenshots looked at by me, none committed):

| Run | Result |
| --- | --- |
| US, START taps then A every 15 s, 1300 s | no stall: the bedroom frame keeps changing, draws 282 000 (300 s) to 1 411 000 (1250 s), threads all waiting or running normally, 0 notifications needed; bedroom with Luke standing, bottom screen "Open Menu" at 600, 900, 1250 s |
| US, same, touch "Open Menu" at 330 s | the menu opens (bottom screen "Close Menu", top screen the party and Artes/Equip/Items/Battle/Cooking/Status/Library/System list); D-pad UP wraps from Artes to System, A opens Load / Config / Records; Load shows "No save data found" (`OpenArchive SaveData` answered "not formatted", no `FormatSaveData`) |
| US, random walk with the circle pad and A, 830 s | walks in the bedroom (camera moves, Luke at the desk); at 830 s `svcBreak` (panic): see below |
| EU (`.cci`, US build), 400 s | movie at 60 s, caption at 120 s, bedroom at 200 and 300 s, no fault |
| JP (own build), 480 s | movie at 60 s, caption with the Japanese and the (Latin-script) line at 150 s, bedroom at 250 and 350 s, no fault |

**Next blocker: AAC.** At 830 s of the walk the title writes a decode request to the DSP binary pipe (codec 1, command 1; words after the 8-byte header: source `0x21f5ba60`, size `0x110`, destination `0x21f600e0` and `0x21f608e0`, 0x800 bytes apart = 1024 samples of 16 bits per channel) after an init and a shutdown message, `DspModel` answers it with an error result (AAC is not decoded) and the title calls `svcBreak`. It needs an AAC-LC decoder (the model has none; ffmpeg or FAAD headers are not on the build host) and the response layout (sample rate, channels, size, samples) from the 3dbrew/Citra notes. Until then a scene that starts AAC audio ends the run.

Not reached: leaving the bedroom (the random walk did not find the door before the panic), a save point (the game never asked for `FormatSaveData`, `CreateFile` or a save write; Load answers "No save data found"), so the save flow is untested. Speed is as before (7 to 10 fps in the field scene).

Confirmed by the user: nothing. Verified by me: the runs above, `ctest` subsets (`arm11_dsp`, `arm11_host_*`) and the CI of PR #20. Never tested: saving, the AAC scene, a real window or sound device, walking out of the room.

## AAC findings (3DS, `tools/arm11` PR #21: the DSP AAC service)

The M9 blocker is gone: the DSP model decodes the AAC the title sends, with an AAC-LC decoder of our own (`ctrhle::aac`, [ADR 0005](https://github.com/To-Recomp/tools/blob/main/docs/adr/0005-aac-decoder.md)), no dependency.

What the title does (US; the clip is the same in both runs below, byte for byte):

- Binary pipe (pipe 3), 32-byte messages as 3dbrew "DSP AAC Decoder" and the Citra notes describe: codec `u16` 1, command `u16` 0 (init, with the `1 / -1 / 1 / 0 / 1 / 0x20` parameters), 1 (decode), 2 (shutdown); result `u32` (the title leaves garbage there, the DSP overwrites it); decode parameters at +8: ADTS source (physical `0x21f5ba60`), size of the frame, destination of channel 0 (`0x21f600e0`) and of channel 1 (`0x21f608e0`), 0x800 apart. **One ADTS frame per request**, 61 requests for the clip; an init when the DSP starts (before any clip), a shutdown and a new init (other parameters) after the clip.
- The stream: AAC-LC, **mono, 48 kHz**, frames of 105 to 282 bytes (1.30 s, 62 464 samples; peak at full scale, RMS about -15 dBFS). The title hands the DSP two destination buffers although the stream is mono; the model writes channel 0 only. What the firmware writes to the second buffer for a mono stream is not documented ([INFERENCE]: the title plays the first). The decoded audio is an audible burst of about 1.3 s in the final mix (both channels, RMS about 6000 in that second of the WAV, against 1000 to 5000 for the music around it).
- Checked by me: the dumped stream (`3ds-run --dump-aac`, not stored) decodes to the same samples as FFmpeg's decoder within 0.5 LSB; the model answered all 61 requests (`AAC: 61 frames decoded, 0 requests failed` in the exit summary). This is a numeric check, not a listening test.

Observed (US, `3ds-run`, scripted START/A taps then a random walk with the circle pad, screenshots looked at by me, none committed; software GPU, 7 to 10 fps):

| Run | Result |
| --- | --- |
| seed 7, 1500 s | AAC clip about 11 minutes into the run (identical to the second run's); at 800 s Luke is on the terrace outside the bedroom, at 1000 to 1400 back in the bedroom; no `svcBreak`, no fault, no unimplemented service |
| seed 11, 1800 s | AAC clip about 8 minutes into the run; terrace (stairs, railings, the wall of the house) from 600 s to 1350 s; at 1500 and 1650 s Luke walks in the garden with the round fountain paving; no fault |

So the bedroom door was found by the walk, a second map loads and plays, and the title asks for no service it did not ask for in the bedroom (still `OpenArchive SaveData` "not formatted", no `FormatSaveData`). The clip plays when Luke leaves the room ([INFERENCE]: it follows the walk to the door in both runs; the scene was not identified).

Not reached: a save point (the title still never asked for `FormatSaveData` or a save write), other AAC uses (a movie other than the opening one, EU/JP: not run), a real sound device. **No new blocker was met in 1800 s**; what limits further exploration is speed: the walk needs 8 to 10 minutes of wall time to leave the bedroom and the fields run at 7 to 10 fps.

Confirmed by the user: nothing. Verified by me: `ctest` (`arm11_aac`, `arm11_dsp`, the rest of the suite is CI's: green on PR #21), the two runs above, the dump against FFmpeg. Never tested: EU/JP with AAC, saving, sound on a real device.

## M11 findings (PS2: VU1 timing, the caption, first rooms; US, JP, undub)

**Title background facets: cause and fix (`ps2recomp` PR #29, tests `tests/vu1_cases_e.hpp`).** The M7 suspicion (micro mode has no vf interlock) was wrong: the VU1 does stall on a vf register that is still in flight, and PCSX2's VU interpreter models exactly that, per lane. Our model stalled too, but too much and in places too little, and flag/Q results are not interlocked, so the clip microcode, which reads flags a fixed number of cycles after the instruction, saw them at the wrong cycle. Differences found by reading PCSX2's interpreter (behaviour, not its code) against ours:

1. The accumulator is forwarded inside the FMAC: `MULA`, `MADDA`, `MADD` issue in consecutive cycles. We stalled 4 cycles on ACC (every matrix multiply was about 12 cycles too long).
2. vf stalls are per lane (a reader of `.y` does not wait for a writer of `.x`).
3. Loads (`LQ`, `LQI`, `LQD`) have the same 4 cycle latency as every vf result; we had none.
4. DIV/SQRT/RSQRT bring the D and I status bits with Q (7/13 cycles), not at issue.
5. `WAITP` and a following EFU instruction are released one cycle before P changes.
6. A branch right after an integer write to the register it tests reads the register as it was before (a chain of writes keeps the value from before the first); a branch waits 4 cycles for an `ILW`/`ILWR` result.
7. When both halves of a pair write the same vf register (or both the clip flag) the lower half is dropped.

Each case has a hand-worked test (a DIV started at cycle c0 gives Q to instructions at c0+7: two `ADDq` probes at c0+6 and c0+7 pin the issue cycle of what came before to the cycle); all eight fail on the old model. Pinned to the wrong model: `test_calls` (an `IBLTZ` directly after the `IADDI` that sets its register: now sees the old value, so a NOP was added). Not modelled: XGKICK reads VU memory at once (the GIF reads it over the following cycles on hardware); the EFU latencies are PCSX2's; the functions use libm, not the VU's polynomials.

**The caption** ("Baticul, the Capital of Light", `map/cap_i06_05.pkb`): the game was not hung. It waits for a confirm press (`--press cross 197 0.25` ends it, the first scene is on screen at 205 s); the earlier runs never pressed after START and A. The frame loop is GS-bound (about 12 000 triangles per frame, host rasteriser), which is why the guest clock is slow (about 2.5 s of wall time per second of guest time in the room) and why the main thread's time profile is almost entirely in the DMA queue wait (0x1a39xx, 0x1a4540), not a stall of the main thread.

Observed (headless, deterministic clock, screenshots looked at by me, none committed):

| Release | Furthest state |
| --- | --- |
| `ps2-us` retail | title (logo, NEW GAME/CONTINUE/CONFIG, background clean), opening movie, New Game, second movie, caption, Luke's bedroom as a cutscene, then the room under control (the d-pad walks Luke; an `Exit` prompt at the door), then the map `map/cap_t05.pkb`: the top of the mansion's staircase (camera behind the banister), then, walking down (d-pad), the outdoor courtyard of the Fabre mansion in Baticul (flower beds, canal, bench, an NPC; Luke walking; reached at about 530 s, screenshots until 760 s). That is the first town/outdoor frame; dialogue boxes render (`Luke: ...Guess I'm hearing things.`). No errors, no `not the start of a recompiled function`, no bus error in the log. |
| `ps2-jp` retail | the same path: title, movie, bedroom cutscene, room under control (330 s run; confirm is circle, both buttons were pressed). |
| `ps2-us` undub | the same path with the English subtitles over the Japanese movie (330 s run). |

Scripted input of these runs (deterministic: the inputs are guest times): START at 60 s, confirm at 100 s, confirm every 4 s from 197 s, d-pad holds from 250 s. A d-pad hold that ends while a map loads leaves Luke where he is, so holds are scripted after the load (a run is deterministic: the same inputs give the same map-load time; it was about 510 s in the 760 s run). The run was not taken further than the courtyard. No feature gap showed up on the way (no VM/SCENANA error, no unimplemented-instruction fault, no DMA/IPU errors, 0 IPU decode errors); the FPU/MMI audit was not done beyond what the code reached.

Confirmed by the user: nothing. Verified by me: the above on the three ISOs; `ps2recomp` unit tests (`ps2rt_vu1_tests`) and the PR #29 CI (Linux, Windows MSVC, DCO) green; full `ps2recomp` ctest on main after the merge (93a8ec7): 38 of 38 passed (run once, locally). Never tested: audio output, a window, CONTINUE, battle, the town streets beyond the courtyard, a run past 760 s, JP and undub past the room.
## M10 findings (3DS, `tools/arm11` PR #22: leaving the bedroom, `--script`, speed)

**The way out of the bedroom.** The room is a round alcove (bed at the top, floor-to-ceiling windows) whose floor continues towards the bottom of the top screen; the camera is fixed, so circle pad directions are screen directions. The front of the room is cut away (black beyond the floor edge). A dog lies at the left and blocks the way down along the left wall; **right a little, then down along the middle**: a prompt "A Exit" appears at the bottom right of the top screen, and A leaves. Seen (screenshots looked at by me, none committed): fade to black, a short scene in the room (Luke close up, speech bubble "...&"), black, then the next area, a stair terrace seen through iron railings with Luke small in the middle and "Open Menu" on the bottom screen, 30 lists/s there. The AAC clip of PR #21 plays on the way without a fault. Walking right along the right wall only runs along a window seat (no exit there).

**`3ds-run --script FILE`** (game agnostic): lines `press KEY AT DURATION`, `stick X Y AT DURATION`, `touch X Y AT DURATION`, optionally `every PERIOD until END`; times are wall-clock seconds or frames (`300f` = the title's 300th GX display transfer). The scripts for this game are plain text in `config/3ds-input/` (`new-game.txt`: START and A taps to Luke's bedroom at about 290 s; `leave-bedroom.txt`: the walk above). Frames do not anchor a whole run: the number of transfers at the bedroom differs by thousands between runs (idle title screens), so the scripts use seconds and tap repeatedly.

**Speed** (software PICA200; the generated code is not the problem). Profile of the bedroom before (perf, 40 s, whole process): fragment pipeline 39 % (`tev` 23 %, fragment 15 %), texture sampling 27 % (`fetch`, `sample_texture`, `filtered`, `decode_texel`, `lround`, `log2f`), rasterizer setup and per-pixel interpolation 10 %, vertex shader interpreter 7 %, render target load/store about 2 %; ARM11 generated code below 0.5 % at `-O1`; the GPU model was 94 % of wall time and only about 2 of 16 cores busy (small draws and small triangles ran on one thread). A frame is two command lists (top, bottom) of about 65 draws; about 0.4 M fragments and 7 full-screen passes per list; 40 % of the written fragments are black.

Changed (all byte-identical: 40 random scenes of `test_pica_scenes` give the same target memory as the previous renderer, and the same at 0 and 5 threads; 187 M game vertices checked against the old register carry-over: 0 differences): vertex shader once per distinct index (345 M to 187 M runs in 330 s) on the pool; triangle setup separated from pixels; draws into one render target queued and shaded in 32x32 tiles, one thread per tile in draw order; register state decoded once per draw; depth/stencil before texturing without alpha test; only the texture units a combiner reads; cheaper texel fetch (no libm `floor`/`lround`). Measured by `bench_pica scene` (synthetic, 20 scenes): CPU 5.5 s to 3.2 s single thread (156 to 122 ns per fragment), wall 4.4 s to 1.0 s with 8 threads.

Field scene, same scripted input (`new-game.txt`, bedroom, window 400-460 s of wall clock, command lists per second / 2 = frames per second; the machine was shared, load average 12-30, so wall numbers move): before 8.4, 8.4, 9.8 fps; after the vertex/tile work (before batching draws) 16.2, 15.1, 17.3 fps (1.8x; 22 fps = 2.9x was seen once on a quieter machine); single worker thread 10.2 fps. With draws batched per render target (final code, PR #22 as merged) the machine was too loaded to compare (load average 20-33, nice 19): 13.0 and 9.6 fps wall, 8570 and 6279 CPU ticks (all threads) for the 60 s window, i.e. about 0.1 CPU-seconds per frame; the matching base runs of that session failed (script quoting) and were not repeated, so **the before/after claim rests on the 8.4-9.8 vs 15.1-17.3 fps runs above (1.8x, 2.9x on a quiet machine) and on the single-thread CPU benchmark (1.7x less CPU)**: the 2x target was met on a quiet machine and not demonstrated under load. Bedroom reached at about 290 s instead of 340 s.

**Generated code `-O0`/`-O1`/`-O2`**: `-O0` and `-O2` builds were *not* measured (out of time); at `-O1` the ARM11 code is under 0.5 % of the CPU time in the field scene, so the optimisation level does not decide fps; `-O1` compiles the whole title in 1.5 to 2.5 minutes (`-j2` to `-j3`, ccache warm or not).

**Host GPU backend**: proposal only at the time of M10 (built in M12 below), [ADR 0006](https://github.com/To-Recomp/tools/blob/main/docs/adr/0006-host-gpu-backend.md) (OpenGL 3.3 first, shader translation to GLSL, TEV in generated fragment shaders, surfaces cached against guest memory with lazy write-back, software model kept as reference and fallback).

**Remaining blockers**: speed is still 10-20 fps (the title wants 30), so scripted runs take 5 minutes to reach the bedroom; no save point found (the title still never asked for `FormatSaveData`); the terrace and further areas only glanced at; fragment lighting and procedural textures not asked for so far; no real window/sound device tested.

Confirmed by the user: nothing. Verified by me: the runs above, `ctest` subsets (frontend, pica_*, hle, dsp, aac, host_*), CI of PR #22 (green, merged). Never tested: EU/JP with these changes, saving, a real display.

## M12 findings (3DS, `tools/arm11` PR #23: the host GPU backend)

**What was built.** `3ds-run --gpu gl` runs the PICA200 on OpenGL 3.3 core through SDL3 ([ADR 0006](https://github.com/To-Recomp/tools/blob/main/docs/adr/0006-host-gpu-backend.md), section "Implementation"): vertex programs translated to GLSL, the fragment pipeline generated per combination of combiner stages, render targets as host textures bound to guest addresses and written back to memory only when something reads them, display transfers and the window presentation on the host, the software model as the reference and as the fallback for what the host path cannot draw. `--gpu software` (the default) is unchanged: `test_pica_scenes` gives the same hashes as before. New debugging aids: `--gpu-compare DIR` (the host backend as a shadow beside the software model on the real title, LCD images compared after every display transfer) and `--window-screenshot N FILE`.

**What the title uses** (the `gl:` line of the exit summary counts the features of the draws of a 462 s US run, 1.6 M draws, up to the bedroom): triangle strips (1.54 M draws; lists 68 k; **no fans**), table fog (1.30 M), alpha test (454 k), blending (all), scissor (all), face culling (533 k), depth test (1.36 M), bilinear textures (1.24 M), mipmaps (1.04 M), texture formats RGBA8 (26 k), ETC1 (166 k) and ETC1A4 (1.23 M), five combiner stages in every draw. **Not used in this run**: stencil, logic operations, the w-buffer, geometry shaders (every draw took the host path: 0 left to the software model), fragment lighting, procedural textures. Only the screenshots made the host backend write surfaces back (4 write-backs in 462 s).

**Speed** (US, `--window 1` on the Wayland session, `new-game.txt`, the frame count between 400 s and 460 s of wall clock; frames = display transfers / 2; machine shared with other jobs; load average at the start of each run in brackets):

| | run 1 | run 2 | run 3 |
|---|---|---|---|
| software | 33.7 fps (14.0) | 37.1 fps (4.3) | 34.9 fps (3.6) |
| host GPU (OpenGL) | 45.0 fps (12.8) | 45.0 fps (9.5) | 45.0 fps (12.0) |

The host runs are the title's own pace, not what the backend can do: 90 display transfers per second in all three runs (the same command list counts to the unit). The CPU time of the process (all threads) between 400 s and 460 s, one run each: software 195 s (3.3 cores busy; about 105 ms per frame), host 12.0 s (0.2 core; about 4.4 ms per frame), i.e. 24 times less CPU per frame (load average 14 and 6). The software numbers are higher than M10's 10-20 fps because the machine was less loaded in these runs and the model has the M10 speed-ups; they are not comparable with M10's.

**Quality, measured**:
- the window as shown at 430 s of each run (same game state, Luke idle in the bedroom, both screens in the 400x480 window), software against host: 86.2 % of the pixels equal, 99.2 % within 2 levels, 99.82 % within 8, 0.18 % (350 of 192 000 pixels, edges of triangles; the largest difference 144) beyond; two software runs against each other: 99.93 % equal. I looked at both: the same picture.
- `--gpu-compare` on the real title (the software model draws, the host backend draws beside it, every display transfer compared byte for byte): US, 420 s through the title screen, the opening movie, the prologue movie, the bedroom (24 067 transfers, 6.5 GB): 92.31 % of the bytes equal, 7.23 % within 2, 0.36 % within 8, 0.096 % further off (the worst frame: 2 759 of 288 000 bytes); the differences are the edges of triangles and the rounding of bilinear filters. EU (the same code as US) 75 s: 95.11 % equal, 0.012 % further off; JP 75 s: 94.58 % equal, 0.010 % further off.
- tests (`tools/arm11`): flat primitives, clears, logic operations, fog (linear and table), scissor, culling and the w-buffer byte for byte; bilinear textures within 1 level on every pixel; nearest textures 99.5 % within 2; blending within 2 levels; 16 random scenes of every feature 99.7 % bytes equal; every vertex instruction family and control structure of the translator against the interpreter on random inputs.

**What ran on real OpenGL, what did not.** Ran: all the GL tests (`arm11_pica_gl`, `arm11_window_gl`, `arm11_host_hle_gsp`) on Mesa 26.3.2 radeonsi (an AMD iGPU through offscreen EGL, SDL's offscreen video driver) and on Mesa llvmpipe; `3ds-run --gpu gl` headless on US, EU (US build) and JP for 40 to 462 s; six windowed runs (3 software, 3 host) and one more pair for the CPU time on a Wayland compositor with a discrete AMD GPU; the shadow comparisons above. Only on paper or untried: other GPU vendors and drivers, an X11 window, Windows and macOS, OpenGL ES, the stencil / logic-operation / w-buffer / geometry-shader paths on the real title (they ran in the synthetic tests and in the random scenes only), EU and JP beyond the title and the prologue movie, the CPU/GPU overlap of an asynchronous queue (not built), upscaling, Vulkan, fragment lighting and procedural textures (not implemented, as in the software model). CI (`ubuntu-latest`) has no SDL3, so it does not run the GL tests.

**Found on the way**: a `glUniform4i` on an `ivec2` made every display transfer an `INVALID_OPERATION` that only the next draw reported (the movie turned black); two numberings of the colour formats (framebuffer register and transfer flags swap RGB565 and RGB5A1); alpha test functions "never" and "always"; the software model's triangle fan draws a bogus first triangle (not used by the title; left as it is).

**Default**: `--gpu software` is still the default. The host path needs an OpenGL 3.3 context and `--gpu gl` without one is an error; the criterion in the task (the host path matches the reference on the test scenes within a documented tolerance) is met, so switching the default is a one-line change that is left to the owner after seeing the window.

Confirmed by the user: nothing. Verified by me: the runs and the tests above. Never tested: see "Only on paper or untried".

## M12 findings (PS2: speed, `--script`, input scripts; `ps2recomp` PR #36)

**Profile** (US, deterministic clock, `perf`, whole run 0-300 s guest, before): GS rasteriser about 51 % of samples (`pixel` 27 %, `draw_triangle` 16 %, texture fetch/sample 7 %), VU1 interpreter about 29 %, the game's own DMA-wait spin loop (`0x1a4430`) 4 %, mutex locking (a lock per GS register write) 5 %; IOP CPU, IPU, SPU2 and the rest of the generated EE code each under 1 %. Everything ran on one thread (the GS drew in step on the EE thread). A capture of the GS ops of guest 245-280 s replays in 13.8 s of CPU, so that window was far less GS-bound than the title and movie.

**Changes** (all output-identical): the GIF parses the stream on the submitting thread and a worker draws (SIGNAL/FINISH/LABEL take effect at once, anything that reads local memory drains first, so the program sees what it saw with the GS in step; `--gs-sync` restores that); triangles are batched and drawn in 16-row bands on the thread pool, each band in kick order (a texture that overlaps the buffers being drawn is drawn in order, unbatched); one lock per batch of register writes; VU1 lane maths templated per instruction, decoded-pair cache, inline hot lower ops, `fpu::out` without libm. Checked by GS and VU1 replays of captured streams (equal hashes: 41.5 M GS ops, 29 512 VU1 runs; VU1 replay 5.5 s to 3.7 s), by new unit tests (pipelined = synchronous, banded = immediate, `fpu::out` against the old formula) and by `--hash-at` at 100/150/200/250/300 s: RAM and GS hashes equal to main's.

**Speed** (window 200-300 s guest, shared machine, load average 6-14, so wall times move): main 278, 339, 346 s; pipelined GS with banded triangles about 110 s (112.8, 109), i.e. 2.5-3.2x. The last VU1 changes were not timed over the window. The target of 3x is not reliably met: the EE thread is now the limit (100 % busy, about 75 % of it the VU1 interpreter at about 16 ns per VU cycle; the GS thread is 63 % busy; the spin loop is about 11 % of EE time and cannot be skipped without changing guest timing).

**`--script`** (runner, same format as the 3DS runner: `press`, `stick`, `rstick`, `every P until E`, seconds or `300f`). Scripts: `config/ps2-input/new-game.txt` (START at 60 s skips the movie, confirm taps every 4 s answer New Game, the caption and the cutscenes) and `walk.txt` (repeating d-pad cycles down / right / down, so a hold cut short by a map load is repeated). Run with `--script new-game.txt --script walk.txt` on the US retail disc: Luke is under control in the bedroom at about 330 s and the courtyard of the Fabre mansion is on screen by 380 s (screenshot looked at, none committed); the 600 s guest run took 12 min of wall time on this machine, 400 s guest 5.7 min. Not run on JP or undub with these files (JP confirms with circle).

**Window, `--realtime`** (SDL2 fetched with `-DPS2RT_FETCH_SDL=ON`; X11): a window opens, but the same scripted run is still in the bedroom at 420 s, where the deterministic run was in the courtyard at 380 s: the machine is slower than real time (loads and busy scenes), so it is not playable. No fps counter exists; I did not measure it. What blocks it: the EE thread (VU1 interpreter) as above, map and movie loads, the software rasteriser on busy scenes. Audio, controller and keyboard were not tried.

Confirmed by the user: nothing. Verified by me: the above on the US retail ISO; full `ps2recomp` ctest (39 of 39, run once). Never tested: JP/undub with these scripts, audio, controller, CONTINUE, battle, Windows speed.

## M13 findings (3DS, `tools/arm11`: `--gpu auto`, the save flow, `--control`)

**`--gpu auto` is the default**: OpenGL when the run has `--window` and a context can be made, else the software model, logged once with the reason; `software` and `gl` stay explicit (`gl` without a context is an error). Runs here used `SDL_VIDEODRIVER=offscreen --window 1` on Mesa (radeonsi, EGL offscreen): `3ds-run: --gpu auto: using the OpenGL backend`; the bedroom is reached at about 300 s, the terrace at about 500 s.

**Saving works, end to end (US cartridge).** Why earlier runs never saw a save: (1) the title only offers **Save** at a save point, never in the System menu elsewhere (System shows Load / Config / Records); the first save point is in the entrance hall of Luke's mansion (courtyard, east gallery door "A Enter", corridor down to "A Exit", hall: a glowing sphere at a cannon, prompt "A Save" at the bottom right of the top screen); (2) the title asks `FormatThisUserSaveData` (0x080F, unimplemented before) when Save finds the archive unformatted: `block size 0x200, 16 directories, 16 files, duplicate data 1`, then "Finished formatting."; the Load screen with an unformatted archive says "No save data found" and never formats. With the archive formatted the title lists the root directory (`OpenDirectory`, `Read`, `Close`), polls `GetFreeBytes` (thousands of times on the Save/Load screens), and a save does `CreateDirectory` x2, `DeleteFile` x2, `OpenFile`, 7 `Write`, `Flush` x2, `ControlArchive` (commit) x2, writing `TOA_000/TOA_000` (49 120 bytes) and `TOASYS/TOASYS` (1 860 bytes). The save dialogs ("Creating new save data? Yes/No", "Load selected data?") start on No: UP then A. Inputs are seen late and sometimes lost: hold keys about 0.2 s and leave 3-4 s between them.

Implemented (tests in the PR): the host-directory save archive per 3dbrew/Citra: Format (FormatSaveData, FormatThisUserSaveData), GetFormatInfo, CreateFile (fixed size), Delete/Rename of files and directories, DeleteDirectoryRecursively, OpenDirectory with FSDir Read (0x228-byte entries), open modes, capacity from the ExHeader save data size with whole-block accounting (`0xC86044D2`), GetFreeBytes, ControlArchive commit. Not modelled: rollback of uncommitted changes, enforcement of the directory/file counts, timestamps. Error values for exists/not-empty are Citra's / [INFERENCE].

**Across process restarts (confirmed by screenshots I looked at):** save in slot 1 in the hall (Time 0:29, Baticul, Luke's Residence), process ended, new process on the same `--save-dir`: START taps from 14 s land on the Load screen (slot 1 listed with the save), Yes, "Finishing loading.", and the game is back in the entrance hall with the "A Save" prompt. A save made from a clean directory (title formats it itself) worked too (slot 1, 0:31). Both were hand-driven with the new `3ds-run --control FILE` (live commands appended to a file). Scripts in `config/3ds-input/`: `continue.txt` (the restart half, seen working), `save.txt` and `to-save-point.txt` (recorded from the hand-driven run; **a scripted replay of the route was not run**, the route has many timing-sensitive steps).

Confirmed by the user: nothing. Verified by me: the above on US (GL backend); ctest hle/frontend/container/host_hle_gsp. Never tested: JP and EU save/load (same build as US for EU; JP is a different build: not run), the software backend for the save flow, other save slots, overwriting a save, a save past the capacity, a real window.

## M13 findings (PS2: VU1 engine, GS host backend, spin skip; `ps2recomp` PR #42)

**Measured first.** Captures of the US scripted run (`game_run --capture-vu1 / --capture-gs`, replayed with `ps2-replay`; none committed) show that the courtyard walk is not GS- or VU1-bound in the windows looked at: 8000 VU1 runs at 380 s cost 0.34 s (3 % of the EE thread, 650 runs/s; M12's 29 % was the title and cut scenes), and 6 M GS ops (about 5 s of guest time) take 1.3 s in the software rasterizer. The whole run draws 204 M primitives / 17 G pixels in 392 s, 83 % of them one state: strips, CT32 frame, **Z16S** depth, T8/T4 CLUT texture, STQ, bilinear, alpha test A>=1 with AFAIL=FB_ONLY, blend `(Cs-Cd)*As+Cd`, fog, FBA.

**VU1** ([ADR 0004](https://github.com/To-Recomp/ps2recomp/blob/main/docs/adr/0004-vu1-engine-and-translation.md)): SSE2 routines for the FMAC instructions (double-precision arithmetic as before, bit-exact), lazily applied flag pipeline, more decoded lower ops. 21.4 to 16.7 ns per VU cycle (22 %). Equality: 70 000 random microprograms against the frozen old interpreter, 8000 captured game runs (reference, new engine and recorded hashes equal), full-game `--hash-at` at 100/200/300 s equal. A translator (AOT at `prepare`: the programs sit in CVM data in several places and the timing model forces dynamic checks anyway; or a JIT) was evaluated and rejected: the VU1 is 3 % in the measured scene.

**Idle skip** (`spin_poll`, generator marks loops with no store/call/trap; the runtime skips the passes of a time slice once a pass leaves the registers unchanged and charges the budget exactly). The wait in `f_001a4430` is such a loop (it polls two gp-relative words the DMA interrupt handler writes). Result: the picture and all hashes equal up to 392 s, **but the memory hash at 400 s differs** (`de5e6d22e43f92b7` against `7c26314f84f85b3c`; the GS hash at 400 s is equal; bisected: the VU1 changes are not the cause, the skip is; cause not found), so it is **off by default** (`PS2RT_SPIN=1` enables it); the difference is not explained.

**GS backend** ([ADR 0005](https://github.com/To-Recomp/ps2recomp/blob/main/docs/adr/0005-gs-host-backend.md)): `GsBackend` interface, software reference, OpenGL 3.3 core backend through surfaceless EGL (page-granular surfaces over GS memory, lazy write-back, texture cache, CLUT expanded at decode, blends in fixed function or in the shader against a frame copy), `--gs software|gl`, `--gs-compare`, `ps2-replay gs --compare`. Tests `ps2rt_gs_gl_tests` (flat, strips, sprites, depth, nearest textures byte for byte or within 0.03 %, bilinear/blend/fog within a few levels). Picture agreement on captured windows (bytes equal / within 2 / within 8 / further): title 78/11/6/5 %, movie 100 % (hash equal), bedroom 96/2/0.4/0.9 %, courtyard 88/9/2/0.9 %.

**Speed, scripted US run to 400 s guest, headless, deterministic clock, machine shared (load average 6 to 10 at the start of each run); wall seconds and process CPU (user) seconds:**

| | run 1 | run 2 | run 3 |
|---|---|---|---|
| before (main), software | 401 / 1090 (run 1), 425 / 1088 (run 2) | | |
| software GS, SSE2 VU1, spin skip on | 339 / 950 (load 6.4) | 402 / 1004 (6.6) | 381 / 1013 (8.3) |
| `--gs gl`, same | 417 / 582 (8.6) | 473 / 644 (9.7) | 419 / 574 (9.9) |

Wall seconds per 100 s of guest time (software GS, three runs): 50-75, 81-94, 122-136; `--gs gl`: 45-49, 71-99, 151-180. So the host backend uses about 40 % less CPU and is as fast or faster in the first 300 s but **slower in the courtyard** (GS thread: texture decode of T8 pages the host drew into, write-backs of pages shared with other surfaces, refused primitives); in guest frames per wall second the walk runs at 0.9 to 1.2 (software) and 0.8 to 1.0 (gl) times real time, i.e. **still not real time**. The software numbers are better than before mostly by the VU1 and by less load: I did not isolate the spin skip's share (it is the one change that alters a hash). `PS2RT_SPIN` is off in the table's "before" and on in "software" (the three software runs have the spin skip on; their 400 s memory hash is `de5e6d22e43f92b7`); a rerun with it off was only done once for the hashes (345 s, 954 s user).

**What ran on real OpenGL, what did not.** Real: Mesa 26.3.2 radeonsi (iGPU, surfaceless EGL) for all runs above and the tests, Mesa llvmpipe for the tests. Never tried: other vendors, Windows/macOS (the backend is Linux/BSD EGL only), a window (the SDL frontend still reads the frame through GS memory), the backend with the opening movie's window.

**Remaining blockers to real time**: the EE thread (generated code plus the VU1) and the kernel's time-slice structure, the GS host backend's texture decoding and write-backs in scenes that render into memory shared with other buffers, 32-bit Z precision, refused primitive kinds (lines, points, DATE), IOP and movie loads. The 400 s memory hash difference of the spin skip is unexplained.

Confirmed by the user: nothing. Verified by me: the numbers above, `ps2recomp` ctest 42 of 42 (run once, locally), tests above on radeonsi and llvmpipe. Never tested: JP, undub, audio, controller, windowed GL.

## M14 findings (PS2 US: first save point, saving, loading across a restart; `ps2recomp` PR #43)

**Route.** From the courtyard (400 s) to the first save point (glowing sphere beside the cannon in the entrance hall of Luke's mansion, "Save" prompt at 744 s): `config/ps2-input/to-save-point.txt`, recorded from a hand-driven run (`game_run --control`, which now prints the guest time of each press and screenshot). Route: courtyard, east along the canal, stairs to the gallery door ("Enter"), corridor (a soldier: "you have a visitor in the entrance hall"), down to "Exit", hall, left to the sphere. The first part of the file is a detour to Luke's own door (kept: the replay is deterministic only with the exact inputs). **Replayed as a script twice** (`new-game.txt` + `walk.txt` + `to-save-point.txt`, fresh card and blank card): the same frames as the hand-driven run (screenshot at 704 s identical, "Save" prompt at 754 s). It is about 10 minutes of wall time. A different card state changes the run (see the full-card case below).

**Saving** (screenshots looked at): Save, "Checking memory card" (about 20 s of guest time of `mcGetInfo` polling), slot list, "Create a new game file?" (defaults to No), "Save complete!" (Baticul, Luke's Residence, Luke Lv 2). mcserv traffic of one save, logged with `--iop-log`: GetInfo polled, GetDir (3 calls), then for each of two directories `BASLUS-21386_TOA_000` (game: `BASLUS-21386_TOA_000` 49 096 B, `toa_game.ico` 20 304 B, `icon.sys` 964 B) and `BASLUS-21386_TOASYS` (1 832 B, `toa_sys.ico` 19 810 B, `icon.sys` 964 B): Open (mkdir, create), Write, Flush, Close. **Overwrite** (same slot again, "Overwrite game file?", Yes): the game lists, deletes the files and the directory (4 Delete calls each) and writes everything again; the card ends with the same free clusters. **The card needed no change**: the existing mcserv/mcman implementation served all of this.

**Across a restart** (confirmed by screenshots I looked at): process ended, new process on a copy of the card image, START at 60 s, title (NEW GAME / CONTINUE / CONFIG visible at 68 s), confirm: the Load list shows slot 1 (Luke Lv 2, 0:12:55 = the overwritten save), "Load selected game file?" Yes, "Load complete!", confirm: Luke is back on the save point with the "Save" prompt. Timings in `continue.txt` / `save.txt` come from that hand-driven run and were **not replayed as scripts**.

**Blank card** (an empty image file: unformatted): Save asks "Unformatted memory card (PS2) in MEMORY CARD slot 1. Do you wish to format?"; No leads to "Cancel save?" and back to the question; Yes: one Format call, "Format complete!", slot list, save works (`ps2-memcard ls` shows both directories). **Full card** (`ps2-memcard fill FILE 60`, 60 free clusters): New Game shows "Insufficient free space on memory card (PS2) in MEMORY CARD slot 1 ... System data: 27KB or more, Game data: 73KB or more per data file. Start game anyway?" (Yes/No), so the game reads the free clusters of `mcGetInfo` and the numbers match the real sizes above. The run after "Yes" is shifted by the extra dialog and the opening (the bedroom at 454 s instead of 330 s), so the scripted route no longer fits; the save attempt on a full card was **not reached**. **No card** (`--memcard ""`): not run. Unit tests cover the full-device and no-card RPC paths and now the save-slot cycle across a restart.

**Runner fix found on the way** (`ps2recomp` PR #43): `Gif::flush()` (screenshots through `--control`) waited for an idle GS and hung for good in GS-bound scenes; it now waits for the batches handed over before the call (test fails on the old code). Also noted: the title menu can be absent in screenshots taken before about 60 s.

Confirmed by the user: nothing. Verified by me: the above on the US retail disc, `ps2rt_gs_tests`, `ps2rt_memcard_tests`. **Never tested**: JP and undub (circle confirms; the route and scripts are US-only), a full-card save attempt, no card, other slots, the second card slot, real-time play.

## M15 findings (Windows: `toa-prepare` for PS2 and 3DS; `ps2recomp` PR #44, `tools` PR #25)

Machine: the owner's Windows 11 box (i7-6700K, 30 GB, GTX 980), reached over SSH. Nothing but Python was installed there and no user is logged in (no desktop session). Everything was put in one scratch folder (portable CMake 4.5, Ninja, Python 3.12 embeddable, LLVM-MinGW 20261215 with clang++ and libc++), so the compiler was **clang-mingw, not MSVC**; MSVC was exercised in CI only. Images were copied with rsync and never committed.

Observed (screenshots looked at by me, none committed):

| | Result on Windows |
| --- | --- |
| `ps2-us` through `toa-prepare --sdl fetch --link` (SDL2 built in) | prepared; headless run reaches the title screen (logo, NEW GAME / CONTINUE / CONFIG) at 58 s of guest time with `config/ps2-input/title.txt`; the same through `toa-start` (SDL on its dummy video and audio drivers, window code path) in a data folder with an accent in its name; the run was at the opening movie at guest 30 s |
| `3ds-us` through `toa-prepare --sdl fetch` (SDL3 built in) | prepared (146 s compile at 6 jobs, 446 steps); `3ds-run --window 1` on the dummy drivers (software renderer) plays the movie, `START` at 14 s reaches the title (New Game / Continue / Config) by 90 s, 0 faults in 100 s |
| cancel and resume | `--cancel-file` during the compile: `result cancelled 130`, no compiler process left; `--resume` finished |

What had to change (all fixed, merged): `runtime.cpp` lacked `<cstdlib>`; the static SDL2 runner asked for `SDL_main` (SDL2main linked, the runner has its own `main`): the front ends define `SDL_MAIN_HANDLED` and call `SDL_SetMainReady()`; a data folder with a non-ASCII name broke `ps2-gen` under libc++ (narrow paths are UTF-8 there, ANSI in argv): the executables (`ps2-gen`, `ps2-analyze`, `ps2-memcard`, `game_run`, `arm11-gen`, `arm11-analyze`, `3ds-run`) embed a manifest that makes the code page UTF-8 (MSVC merges it, MinGW toolchains use windres); MinGW builds link statically (no runtime DLLs: `game_run.exe` failed with 0xC0000135 otherwise). 3DS: the runtime had only `mmap`, `posix_memalign`, `__atomic` builtins, `__int128`, `fseeko`/`off_t` (32 bits on Windows: the image is 2 GiB), `unistd.h`, `dirent.h` as POSIX parts; threads, timers and thread-local state were already `std::`. They are behind `arm11rt/platform.hpp`. The save archive closes its file streams under a path before deleting or moving it (Windows cannot) and takes UTF-8 names. `arm11-gen` output on Linux is byte-identical (the JP generated tree of another run was regenerated and compared, only `CMakeLists.txt` differs by the MSVC and static-link lines). `toa-prepare` no longer refuses 3DS on Windows, `--sdl fetch` works for 3DS (SDL3 3.4.22), a data folder longer than about 125 characters gets a `warn` (260-character limit), `toa-prepare.cmd` and `toa-start.cmd` fall back to `python` when there is no `py` launcher.

CI: `tools` has a Windows job (MSVC, with and without a fetched SDL3): libraries, generator, host, 18 unit tests and `arm11_gen_cli`, which generates a program from a synthetic image, builds the CMake project with the compiler CMake chose and runs it (exit code 7). The POSIX-only end-to-end tests (`arm11_e2e_*`, `arm11_host_*`: fork, pipes, GNU command lines) are not built on Windows. `ps2recomp` already built with MSVC.

Not working or not done: a real window (no desktop session on the box: SDL's dummy drivers only), sound, controller, the OpenGL backend on a real GPU, MSVC compiling the 40 MB of generated PS2 C++ or the generated 3DS code of a real game (CI builds synthetic programs only), saving and loading in the real game on Windows (the PS2 route and the 3DS `save.txt` were not run there; the save archive is covered by `arm11_hle` under MSVC), `3ds-jp`, PS2 JP and undub, a PS2 run past the title. Long paths were not tried beyond the warning. Wine runs of the mingw test binaries on Linux passed (not part of CI).

Confirmed by the user: nothing. Verified by me: the table above (one run each), the CI jobs, the Python tests. Never tested: the items under "Not working or not done".

## M16 findings (PS2: JP and undub save and load, no card, full card; EE thread speed; `ps2recomp` PR #49)

**JP and undub, scripted to the save point, saved, restarted, Continue** (`config/ps2-input/`, screenshots looked at by me, none committed). JP confirms with circle (`*-jp.txt`, copies of the US scripts with circle for cross, a test keeps them equal): `new-game-jp` + `walk` + `to-save-point-jp` + `save-jp` on the Redump JP disc and a formatted card: bedroom at 330 s, courtyard at 400 s, Luke on the sphere with the "セーブ" prompt at 745 s (circle icon), the slot list, "セーブが完了しました。" (バチカル ルーク邸, Lv 2, 0:11:27), back in the hall at 830 s. Second process, same card, `continue-jp`: Load list with slot 1 (0:11:27), "ロードが完了しました。", Luke on the save point with the prompt at 150 s. The undub is a US executable: **cross confirms** (the prompts show the cross icon; English text, Japanese voices), the US scripts work unchanged, same times, "Save complete!", Continue loads it back. No generic fault turned up, so nothing was changed in the runtime for this.

**No card (`--memcard ""`) and full card (`ps2-memcard fill CARD 60`)**, undub: at boot, right after START skips the movie, the game stops on "No memory card (PS2) in MEMORY CARD slot 1. A memory card (PS2) with the following amount of free space is required to save Tales of the Abyss data: System data: 27KB or more, Game data: 73KB or more per data file. Start game anyway?" (full card: "Insufficient free space on memory card (PS2) in MEMORY CARD slot 1 ..."), Yes is the default; the opening movie starts only after the answer (so a START before the answer does nothing). With a card the game never asks. After Yes the game plays like with a card (Luke's bedroom, courtyard, the save point). At the save point Save opens the Save screen with a notice, "No memory card (PS2) in MEMORY CARD slot 1." or the "Insufficient free space" text, and writes nothing (the full card still lists only FILLER, 60 free clusters); the game keeps running, further confirms reopen the same notice. The scripts for this boot are the US ones with the card answer first and everything 40 s later (`*-cardwarn.txt`; 40 is a multiple of the 4 s taps and 10 s d-pad cycles; the first replay reached the save point at 785 s, as predicted). Not tried: JP text of the warning, formatting from the Save screen of a full card, the game's behaviour if the card is removed during play.

**EE thread, measured first.** `perf record` of the scripted US run (to 400 s guest): GS thread and row pool 69 % of user cycles, the EE thread 25 %; in the EE thread VU1 is 20 points and the **generated game code 0.14 points**, kernel/IOP/SPU2 about 1.4. The poll points, indirect calls and memory access of the generated code are not what limits the EE thread, so the "function call overhead / page table lookups" suspicion is refuted for this scene (RAM access has no page table: one masked bounds check). What changed ([ADR 0006](https://github.com/To-Recomp/ps2recomp/blob/main/docs/adr/0006-ee-thread-cost-and-the-spin-skip.md)): (1) **the spin skip hash difference is explained and fixed**: a skip trusted two visits of a loop's back edge with equal registers, but when the loop had been left and entered again in between (other code and stores ran) the match was chance and time was charged for passes that would not have run; a visit now counts only if the poll count since the last one is one pass (`1 + k * 64`), and VU0 is part of the compare; the memory and GS hashes at every second from 380 to 400 s equal those of the run without the skip (`7c26314f84f85b3c` at 400 s), so **the skip is on by default** (`PS2RT_SPIN=0` off); (2) indirect calls go through a direct-mapped cache (6.2 to 2.1 ns in isolation); (3) `lq`/`sq` are inline and `$zero` a constant.

**Speed, three runs each, 400 s guest, headless, load average 3 to 6, hashes at 100, 150, 200, 250, 300, 350, 380, 390, 400 s equal in all six:** main 351, 350, 350 s wall (user CPU 888, 880, 879 s, 20.46 T instructions); this change 330, 331, 330 s (833, 833, 838 s, 18.75 T): **6 % less wall time, 8.3 % fewer instructions**, from the skip. Still about 1.2 times real time at best in this scene and **not a step to real time**: the GS (`pixel`, `raster_tri`, texture fetch) and VU1 are where the cycles are. Generated code `-O3`/`-O2`/`-O1` (200 s window, equal hashes): 5.77, 5.74, 5.81 T instructions, 1.39, 1.41, 1.51 T cycles; building the 40 MB of C++ at 4 jobs 332, 368, 231 user seconds (one build each): `-O1` saves about 30 % of the compile CPU for about 6 % more cycles, `-O2` gains nothing, LTO not tried. While these runs were made the host load average was 30 to 235 at times, so earlier runs of this work only give instruction counts.

Confirmed by the user: nothing. Verified by me: the above (screenshots looked at; JP, undub, US only; `ps2recomp` ctest 42 of 42; `tests/test_ps2_input.py`). Never tested: audio, controller, a window, real-time play, Windows, `-O` levels on MSVC, the GL backend with these changes.

## M17 findings (PS2: speed, GL backend, VU1, presenting; `ps2recomp` PRs #50 and #51, [ADR 0007](https://github.com/To-Recomp/ps2recomp/blob/main/docs/adr/0007-speed-texels-presenting-fmac.md))

**Profile again** (US scripted run, 400 s guest, `perf record`, load average 13-20): GS thread and row pool 69 % of user cycles, EE thread 27 % (VU1 about 21 points). Courtyard capture (`ps2-replay gs`, 6 M ops): the GL backend did 10 012 write-backs, **7638 of them "texture decoded from memory"**: the game reads its Z16S depth buffer page by page as a T8 texture; each read-back stalls the CPU until the GPU is idle (13.0 s wall for 2.1 s CPU under load, against 2.8 s software).

**Changes.** (1) GL: texels of pages a host surface holds newer are made on the GPU (a texture pass with the page tables as textures) instead of read back; page-table walks for decode/upload/write-back. (2) VU1: AVX2 FMAC (bit-identical to SSE2), vector ITOF/FTOI/ABS/CLIP, flag readers and LQI/SQI in the fast path: 17.5 to 10.9 ns per VU cycle on 8000 captured runs (replay hash equal). (3) Presenting: the SDL window gets an OpenGL context that the GL backend draws with and shows the picture on straight from its surfaces (`Gs::present`), CPU composition only for buffers the host never drew. (4) `--speed`, window title fps, summary line, per-thread CPU per guest second (`ps2-ee`, `ps2-gs`, `ps2-gs-row`), `scripts/speed-run.sh`. (5) **Bug found by the baseline**: the row pool could run a chunk twice and hang every thread (one of three baseline runs stopped for good); fixed in PR #50 with a stress test that hangs/fails on the old pool.

**Replay of the courtyard capture, idle machine** (wall / CPU): software 1.33 s / 2.66 s both builds (hash equal); GL before 2.38 s / 1.51 s, GL after **1.11 s / 0.93 s** (memory hash equal to the old GL path). Bedroom capture: GL 0.61 to 0.54 s.

**Whole run, 400 s guest, headless, one run each** (load average 6 to 14, so wall times are loose; hashes at 100/200/300/380/400 s equal in all software runs; `--gs gl` RAM hash equal to software, GS hash equal between old and new GL):

| | wall s | instructions (user) | note |
|---|---|---|---|
| before, software | 448, 421 (two runs; a third hung in the row pool) | 18.75 T | |
| after, software | 400 (0.999x real time over the whole run) | 17.88 T | courtyard: ps2-ee 1.1-1.4, ps2-gs 1.9, row workers 2.2 CPU-s per guest second, 0.47-0.53x |
| before, `--gs gl` | 646 | 11.48 T | |
| after, `--gs gl` | 423 (0.946x) | 8.82 T | courtyard 0.57x: ps2-ee 1.25, ps2-gs 1.17 |

**Target (>= 1.0x in the courtyard) not reached**: 0.47-0.57x under this load. Next bottleneck: the EE thread, 1.1-1.4 CPU seconds per guest second in the courtyard under contention (VU1 plus generated code), and with the software GS the GS threads too. Three runs each were planned; only the single runs above completed (the first chain of 10 runs failed at once on a perf option and I ran out of budget), so no run-to-run spread is claimed.

**Window.** The SDL/GL presenting path was written and tested only against an EGL pbuffer standing in for the window (pixel equality with the software composition). **Not run on the real X11 display** (`:0`, XWayland) in this session.

Confirmed by the user: nothing. Verified by me: the above; ps2recomp CI (Linux, Windows MSVC, signoff) green on #50 and #51; the new tests locally. Never tested: other GPUs, Windows GL, audio, gamepad, a real window, JP/undub, the 3-run tables, the AVX2 path on MSVC beyond compilation.

## M18 findings (PS2: speed, window, sound, pad; `ps2recomp` PR #65, [ADR 0008](https://github.com/To-Recomp/ps2recomp/blob/main/docs/adr/0008-vu1-thread-and-kernel-baton.md))

**Profile again** (US scripted run, 400 s guest, `--gs gl`, headless, `perf record`, load average 4 to 13, a GPU shared with other jobs). Two findings. (1) **A thundering herd in the EE kernel**: one condition variable with `notify_all` passed the baton, so each of the ten guest threads woke (about 2200 times a second each) on every hand-over; `ps2-ee` counted 1.1 to 1.4 CPU seconds per guest second, a quarter of it wakeups. One condition variable per guest thread: same hashes, whole run 436 s to 324 s wall (one run each, load 7 to 10). (2) With that gone VU1 was 60 % of the EE thread, although nothing in the machine waits for it (VU1 time is not charged to guest time).

**Changes.** (a) Per-thread baton (above). (b) **VU1 on a thread** (`ps2-vu1`): the VIF decoder stays on the EE thread, what it does to VU1 (UNPACK writes, microcode, PATH2, microprogram starts) is a command stream the VU1 thread runs in order; GS events (SIGNAL/FINISH/LABEL) in its packets are applied at points that depend on the program only (32 batches behind, at GS register reads, when no thread can run, every 128th time check), so the program sees the same at any host speed. `--vu-sync` is the reference. (c) The GL backend drew **alpha test FB_ONLY with the depth write masked** through the software rasterizer (52 560 primitives and 568 890 write-backs, 17 GB read back, in the 400 s run); it is the same as no alpha test and is drawn on the GPU: `ps2-gs` 0.55 to 0.28 CPU seconds per guest second over the whole run. (d) `--gs auto` (GL backend in a window whose context works, software otherwise; `toa-prepare` now writes it into `prepare.json` for window builds). (e) `scripts/wav-check.py` (length, RMS per second, silence, clipping, dominant frequency of a `--wav` dump), a front-end test with a virtual game controller and the SDL dummy audio driver, `--speed` also prints the VU1 thread and GIF batch statistics.

**Results.** State hashes (RAM and GS) at 50/100/150/200 s equal with the VU1 thread and with `--vu-sync` (software GS); RAM hashes at 100/200/300/400 s equal in the `--gs gl` runs of all builds above and equal to the software runs; GS hashes differ between software and GL as before (ADR 0005). CPU seconds per guest second, courtyard (360-400 s), after all changes, `--gs gl`: **`ps2-ee` 0.2, `ps2-vu1` 0.90 to 0.98, `ps2-gs` 0.64 to 0.75**. Whole run (load 6, GPU shared): 489 s wall = 0.82x (one run; earlier runs of the same build family 0.72 to 0.96x at other loads/GPU contention; GPU contention from other jobs moved the GL wall time by up to 2x, so wall ratios of the GL runs are loose). Software GS, first 200 s: 1.55 to 1.65x at load 8 to 36.

**Target (>= 1.0x in the courtyard with the GL backend) not reached on this machine: 0.5x measured in the courtyard (0.14 to 0.48 in the windows measured under GPU contention), three runs not made.** Next bottleneck: **VU1 itself, about 0.9 to 1.0 CPU seconds per guest second in the courtyard (about 11 ns per VU cycle in the interpreter), then the GS thread (0.7)**. Both need to be near 0.5 for margin: a VU1 block translator (ADR 0004's rule is now triggered: VU1 is the thread that limits) or a leaner pair loop, and the remaining GL write-backs (about 900 per 5 s: the frame buffer's last rows over the depth buffer) and the 23 520 draws whose texture is the frame being drawn. Generated-code flags (-O1/-O2/LTO) were not pursued: the generated game code is under 1 % of the EE thread's cycles (ADR 0006), and the EE thread is now 0.2.

**Window, sound, pad.** Real window: `game_run --gs auto` on `DISPLAY=:0` (XWayland) opened an OpenGL window (GL backend, the machine's radeonsi), ran the opening 45 s at **1.000x real time, 59.9 guest frames and 49.6 pictures shown per second**, with an SDL audio device (PulseAudio threads present, 0.01 CPU). Not looked at by a person: **nobody has seen or heard it**; the picture and sound were not compared with anything. The WAV dump (`--wav`, wav-check) was **not measured on the game in this session**; the front-end test checks that the sound device pulls 48 kHz stereo from the source at the device's rate (SDL dummy driver) and `wav-check` is tested on made-up files. Pad: the SDL game controller mapping is tested with a virtual controller (buttons, d-pad, sticks, triggers reach the pad word); **no physical controller was tried**, and the game itself was not driven by the window's pad in this session (scripts write the same pad word).

**Not done (never tested in this session):** walking beyond the courtyard to a first battle, JP and undub repeats of the speed work, the Windows box, a second GPU or driver. The first save point route (M14) and the JP/undub scripts (M16) are unchanged.

Confirmed by the user: nothing. Verified by me: the above, with the hashes and counters quoted; unit tests (`ps2rt_kernel_tests` baton and idle device, `ps2rt_vu1_async_tests`, `ps2rt_gs_gl_tests` FB_ONLY, `ps2rt_frontend_tests`, `ps2_wav_check`).

## Order of work

1. PS2 US (`ps2-us`): find why the CEI sound slot never completes (see M1 findings), then the first GS draw. Reference: PCSX2.
2. PS2 JP (`ps2-jp`) and the undub: the same pipeline with per-release addresses in `config/`.
3. 3DS: front end, code generation, runtime, service HLE, PICA200 and DSP model done (`tools/arm11`); AAC decoding on the DSP binary pipe done (PR #21), the walk leaves the bedroom; next, a save point and speed. Reference: Citra/Lime3DS.

## Not started

Nothing of the milestones above is outstanding for `prepare`: see the next section. Open: audio, controller and window of the prepared builds, Windows.

## M7 findings (PS2, `ps2-us`)

- Second movie (`AS_002.SFD`, TO7MOV.CVM): the CD reads and the Sofdec ES buffer were correct; the DMA ch4 chain started at stale tags because `ps2recomp` overwrote D4_MADR/D4_TADR with the previous transfer's end position on every IPU activity (fixed in ps2recomp PR `feat/toa-scene`). The movie then plays and New Game continues to the location caption "Baticul, the Capital of Light" (screenshots looked at, deterministic run, START at 60 s, A at 100 s).
- After the caption the run stays on it until 260 s (frame loop running, no scene): it waits for a confirm press (see M11).
- Title background black facets: fixed by the VU1 timing model (see M11); the no-interlock suspicion recorded here was wrong.
- JP and undub: not run. Full ps2recomp ctest: not run (only `ps2rt_ipu_tests`).

## 3DS: DSP, GPU and the first frame (tools PR #10)

Cause of the 10-20 s stall: the first `dsp::DSP` stub never produced audio frames and wrote the frame counter where the title owns it. The title (US/EU/JP alike) expects, per 3dbrew and the public Citra-family notes: after pipe-2 initialize, 15 structure addresses (count `0x0F`, frame counter at DSP word `0xBFFF`, source configuration `0x9E92`, status `0x8680`, ...), two regions (`+0x50000`, `+0x70000`, second = first `| 0x10000`, hence the 30 `ConvertProcessAddressFromDspDram` calls), a pipe-2 interrupt every 4.889 ms, and a 32-byte AAC init handshake on pipe 3. `ctrhle`'s `DspModel` does this (no firmware, no audio). Next blockers it exposed, in order, all fixed: `y2r:u` `PingProcess` (0x2A) and the rest of the service; OpenArchive(SaveData) must answer `0xC8A04554` (not formatted), not `0xC8804464`; SVC `GetProcessId` (0x35); kernel timers (0x1A-0x1D); one function-pointer cell inside text (`0x1218bc` US) and offset tables (`sub Rb,pc,#n; ldr; add pc`) missed by discovery; a lost lock caused by a non-atomic `ArbitrateAddress` decrement.

Observed (US 3DS, software PICA200, `3ds-run --screenshot`): the title submits ~80 command lists/s, draws the Bandai Namco Games logo from a 1024x512 ETC1 texture quad (top and bottom LCD), then a black screen with the loading dots. EU (same `.code` hash as US, same binary) shows the identical frame at 6 s. JP not run in this session. Verified by me: the screenshots above (looked at). Confirmed by the user: nothing. Never tested: JP, anything after ~11 s, audio.

Next blockers, in order: (1) at ~11 s the movie decoder thread (VXS2 codec, `0x11cb8c..0x11dd48`) hits `data abort read 0x2a33b418` in recompiled code reached through offset tables (a data pointer computed wrongly or a decode path still missed; 6 more unresolved indirect jumps appeared with the new functions); (2) geometry-shader draws (282 per 10 s: loading dots / sprites) are skipped; (3) SaveData stays unformatted (the title never calls FormatSaveData); (4) AppletUtility 4/7 still guessed; (5) thread priorities are ignored by the baton scheduler.

## 3DS: geometry shader stage, texture filtering (tools PR #12)

Finding that corrects the blocker list above: the "282 geometry-shader draws per 10 s" were **not** geometry shader draws. The title sets `GPUREG_PRIMITIVE_CONFIG` (0x25E) primitive mode 3 ("geometry primitive") with `GPUREG_GEOSTAGE_CONFIG` (0x229) = `0x100` (bits 0-1 = 0, so no geometry shader; bit 8 = triangle elements) and `GPUREG_GSH_*`/`VSH_COM_MODE` all 0, 3 indexed vertices per draw: citro3d-style plain triangle lists. The old skip (`use_gs == 2 || mode == 3`) dropped them, which left black blocks in the "NAMCO TALES STUDIO LTD." frame; drawing mode 3 like a list (Citra's primitive assembler does the same) fills them. A 14 s US run shows the Bandai Namco Games logo, its fade, the namco logo and the studio frame; no draw with `use_gs == 2` was seen before the movie thread fault (`0 geometry draws` in the exit summary), so the geometry stage below is verified by hand-assembled programs only.

Implemented from the 3dbrew register pages and the Citra-family geometry pipeline: `use_gs` (0x229 bits 0-1 = 2, bit 31 variable primitive), `GSH_MISC0` (0x252: mode in bits 0-7, fixed vertex count - 1 in 8-11, stride - 1 in 12-15, start index in 16-23), `GSH_MISC1` (0x254: main vertex count - 1 for variable primitives), `VSH_COM_MODE` (0x244 bit 0, unit-exclusive configuration; while 0 the vertex shader's code and swizzle uploads also reach the geometry unit), the geometry unit's own bank at 0x280 (same layout as 0x2B0), `SH_INPUTBUFFER_CONFIG` (0x289: input attributes - 1), point mode (vertex outputs fill the input registers through the permutation 0x28B/0x28C), fixed-primitive mode (N vertices go to float uniforms from the start index), variable-primitive mode (the index buffer interleaves a vertex count and that many indices; `c0` = count, main vertices keep all outputs, the rest only the first), EMIT/SETEMIT (winding bit 22, primitive-emit bit 23, vertex id bits 24-25; every primitive emit hands over the unit's 3-vertex buffer), `b15` set after each invocation, the two output banks swapped at each EMIT (outputs not written between emits read back their value from two emits ago; reported from hardware by Azahar), and vertex shader outputs compacted by the output mask (0x2BD) before the output semantic map.

Also: bilinear filtering and mipmaps (level of detail from the screen-space gradients of the coordinates in texel units plus the fixed 1.4.8 bias; magnification filter at lod <= 0, minification above; level between `min` and `max` level, nearest = rounded or blended by the mipmap filter bit), shader register writes and attribute floats rounded to 24 bits (16-bit mantissa, nearest-even, exponent range 2^-62..2^63; [INFERENCE]: the rounding mode is not documented publicly, Citra/Azahar do not round at all).

Remaining unimplemented GPU features (the exit summary logs each once): fragment lighting, procedural textures (unit 3), fog, gas and shadow rendering, cube and projective texture types, user clip planes beyond near, the vertex cache, stack-depth limits of the shader unit, texture unit 1-2 coordinate quirks, GPU timing.

Confirmed by the user: nothing. Verified by me: unit tests (`test_pica_shader`, `test_pica_gpu`), the US run and screenshots above (looked at). Never tested: a title draw with the geometry shader on, JP/EU runs, anything after the movie thread fault (~14-17 s).

## Prepare findings (`toa-prepare`, `docs/PREPARE.md`)

Each release below was built with `toa-prepare` from the owner's image into a scratch folder (system GCC 16 and CMake with Ninja, `nice -n 19 ionice -c3`, toolkit made by `tools/make_toolkit.py` from `ps2recomp` e5e83c8 and `tools` f3d06b7, nothing else installed or downloaded except SDL2 for the PS2 runner through `--sdl fetch`; the 3DS runner used the system SDL3) and the prepared runner was started with `packaging/toa-start` to the title screen (screenshot looked at by me, none committed). PS2 runs are headless with the deterministic clock (`config/ps2-input/title.txt`: START at 45 s guest, screenshot at 58 s); 3DS runs with SDL's offscreen video driver (`config/3ds-input/title.txt`, screenshot at 90 s of wall time).

| Release (image) | Prepare | Title screen |
| --- | --- | --- |
| `ps2-us` (Redump retail) | 185 s: verify 34 s (4 GB SHA-1), extract 0.3 s (copy_file_range, reflink), generator 11 s, generate 0.8 s, compile 139 s (541 steps, `-j4`, SDL2 built in), 139 files / 56 MB of C++, instance 4.1 GB (3.8 GB the kept disc) | yes: logo, NEW GAME / CONTINUE / CONFIG |
| `ps2-us` (undub v2.5, recognised by hash as `ps2-us`) | ok | yes (English text, as the US build) |
| `ps2-jp` (Redump retail) | ok | yes (Japanese copyright line) |
| `3ds-us` | 124 s of compile at `-j2` (154 steps), partition 0 kept as `title.cxi`; the first attempt stopped in `generate` because the code-hash check read the program file wrongly (fixed, test added) | yes |
| `3ds-eu` (`.cci`, US build) | ok | yes |
| `3ds-jp` | ok | **not reached** at the time (see M15: it is reached, the earlier runs pressed START at the wrong moment) |

Also seen: a PS2 run with START held 0.3 s skips the movie and then picks NEW GAME on the title (second movie on screen at 70 s): the title script presses for 0.05 s. A cancel (SIGINT) during the real 3DS compile ended the build cleanly (`result cancelled 130`) and `--resume` finished it.

Confirmed by the user: nothing. Verified by me: the table above (one run each, headless), the Python tests (Linux). Never tested: Windows, a window with sound and controller, `3ds-jp` to the title, `--sdl system` on PS2 (SDL2 development files are not installed here), prepare through the launcher itself, a run started by the launcher.

## M15 findings (3DS: JP title, scripts in frames, save/load on JP, US and EU; `tools/arm11` PR #26)

**JP reaches the title; nothing was wrong with JP.** The earlier "START at 14 s does not skip the movie" came from wall-clock input on a loaded host: the boot is paced differently from run to run, so a single START at 14 s sometimes lands before the title can take it. With `--gpu auto` (OpenGL, SDL offscreen) JP shows the logo, the title scene and the menu (New Game / Continue / Config) by 20 to 30 s, idles into the attract movie after about 60 s, and `toa-prepare` then `packaging/toa-start --script title.txt` shows the title (screenshot looked at, 6000 frames). `3ds-jp` is `alpha` in `dumps.toml`.

**The game is deterministic in frames.** Two runs of the same frame-timed script (`press A 9000f 27f`, `stick 0 -156 19225f 1440f`, ...; `f` = the title's GX display transfers) gave pixel-identical screenshots at every compared frame (0.00 mean difference over nine frames), although one run took 205 s of wall time for 19 000 frames and the other 344 s (host load average over 100). Wall-clock scripts, in contrast, differed by 2 000 frames at the same scene and once walked Luke somewhere else. All scripts in `config/3ds-input/` are therefore in frames now (the old ones were wall-clock times of a run on a faster-or-slower host and did not replay; the old `to-save-point.txt` took the route from the terrace to the hall only after a conversion at 90 frames a second). Frame counts: START retried from 1500f, Luke in control in the bedroom at about 17 000f, out of the room and on the terrace by 22 600f, the save point at 65 500f.

**Scripts replayed as real scripts** (`--script new-game.txt --script leave-bedroom.txt --script to-save-point.txt --script save.txt`, screenshots looked at): JP, US, and EU (the EU cartridge on the US build) each reach the bedroom, the terrace, the entrance hall with the prompt "A Save" (JP "A セーブ"), save into slot 1 of a clean directory (the files `files/TOA_000`, `files/TOASYS` appear), and a second process with `continue.txt` on that directory loads slot 1 and stands in the hall again (JP: Place バチカル ルーク邸; US and EU: Baticul, Luke's Residence). Two things the route needed, both found by driving the run by hand (`--control` with frame durations): the prompt "A Save" shows only in a narrow band on the glowing ring (four 4-frame steps up from where the route ends put Luke in it; one 14-frame step left missed it), and the save screen needs long gaps (a notice "checking save data" runs about 300 frames and presses during it are lost; gaps of 900 frames are safe). The prompt and menu texts differ per region; the frames do not.

**Runtime changes (`tools` PR #26):** `--control` durations in frames start the input in frames and the log prints the accepted line as a script line; `--window-screenshot` accepts frames (`6000f`) and its log line says the second and frame.

**Seen and not investigated:** one run on a host in heavy swap (load average above 200) stalled for good: frames stopped at 37 914, the guest thread spun at 100 % in `0x00410904` (JP build) while another waited in `svcArbitrateAddress`. The same frame count was passed by other runs; it was not reproduced, so a scheduling race in the kernel model is possible, not shown.

Confirmed by the user: nothing. Verified by me: the above, one scripted run per release plus the continue run (JP, US, EU), `test_frontend`. Never tested: a second slot, saving in an already formatted directory (the script says to drop one A), JP Rev 1 (only the launch dump was prepared), a loaded host slower than about 40 frames a second, Windows (the 3DS runner is POSIX only).

## M18-3ds findings (3DS: playing past the first save point, fragment lighting; `tools` PR #28)

**Played (US, build from `toa-prepare`, `--gpu auto` on SDL's offscreen driver, hand-driven with `--control`, screenshots looked at by me, none committed).** Frame pace on this machine: about 90 display transfers a second in the mansion (about 45 fps) at load average under 25. After the hall save (70 500 frames, 757 s) a restart with `continue.txt` loads it and Luke stands at "A Save". Reached with no crash, no `svcBreak`, no unimplemented service or syscall and no GPU "not implemented" note: the entrance hall, dialogue with Ramdas (text boxes with close-up camera), the skit screen (Select/START prompt "Another Boring Day"), the east corridor and the gallery hallway with its doors, two rooms (a drawing/lounge room and a guest bedroom), the courtyard east gallery door, the servant's message "you have a visitor in the entrance hall". The `gl:` summary after 600 s: 1.8 M draws, all on the host GPU, 0 by the software model, 18 program compilations, features: alpha test, bilinear, mipmaps, table fog, ETC1/ETC1A4/RGBA8, culling; **no lighting, no procedural texture, no gas/shadow, no cube map, no user clip plane and no geometry-shader draw was asked for in the mansion**.

**Not reached:** Luke's bedroom scene with Guy, the audience room, the courtyard attack, the first battle, Baticul town streets, the field map, the in-game menu beyond what M9 saw. The story is gated by triggers (the White Knight at the Drawing Room says "entry is not permitted while guests are in attendance"; the walkthrough says to go back to Luke's room, which is the far end of the courtyard route in `to-save-point.txt`); I ran out of budget finding the route by hand. So the frame rate in the field and in battle, battle audio and every GPU feature the battle needs are **unmeasured**.

**Built (tools PR #28, tests in it):** fragment lighting in both backends from the 3dbrew register layout (0x140-0x1FF) and the Citra-family model: 8 lights, slot table, directional/point, distance and spot attenuation tables, D0/D1/fresnel/reflect tables with inputs, scale and abs, two-sided, geometric factors, clamp highlights, normal/tangent bump maps, shadow texture selector, fresnel alpha; the vertex quaternion and view vector as varyings; combiner sources 1 and 2. `test_pica_lighting` (hand-worked values, then through a command list) and lighting scenes in `test_pica_gl` (GL against the software model: within 2 levels on at least 99 % of pixels, max difference 10). Control file: `stats` (GPU and service summaries now), `quit` (graceful exit with summary), `play FILE` (a frame script from now), for driving long sessions. Known limits: the quaternion is not sign-flipped across a triangle (Citra's software path does), the procedural texture unit reads as zero, the lighting model is checked against the reference source, not against hardware.

**Window, audio, gamepad, stereo:** the SDL3 window code was read, not run on a screen: all runs were offscreen. `pactl` shows a PulseAudio server and there is no gamepad device here, so audio output and a gamepad were **never tested** beyond the existing dummy-driver tests (`arm11_window`, `arm11_window_gl` pass). The 3D slider is fixed at 0: the title draws one eye and the runner shows it (no stereo output exists).

**Save/load:** the save from the first run (US) loads again after the new runner (restart with `continue.txt`, frame 14 700: hall with "A Save", Luke standing, screenshot looked at). EU and JP were **not** re-run, nor Windows (no work done on the Windows box).

**Never tested:** everything under "not reached", fps >= 30 in field and battle, profiling of ARM code/DSP/GPU threads, EU/JP save after the new code, Windows 3DS run, real window on X11/Wayland, audio device, gamepad.

## M18b-3ds findings (3DS: story gating, save/load on EU and JP, real X11 window, audio, virtual gamepad)

**Story gating in the mansion (US, hand-driven with `--control`, screenshots looked at by me).** Still not past it. What is established: from the hall save, the NE double door leads to the corridor; the servant in the corridor starts an automatic dialogue ("you have a visitor in the entrance hall"); after it Ramdas disappears from the hall (a flag moved), but the Drawing Room (NW door, behind the cannon platform; the screen labels it "Drawing Room") still answers "White Knight: I'm afraid entry is not permitted while guests are in attendance". A walkthrough summary says the next step is to wait in Luke's room (Guy scene, then the audience room); Luke's room is reached by the courtyard route of `to-save-point.txt` read backwards (courtyard door, ring, stairs, terrace), which I did not walk. No route script was committed, no Baticul town, field or battle was reached, and the field and battle fps are **unmeasured**. Frame scripts played through `play FILE` (tools PR #28) are the tool for the next attempt.

**Save and load on EU and JP with the new code (verified, screenshots looked at):** `new-game.txt`, `leave-bedroom.txt`, `to-save-point.txt`, `save.txt` replayed on `3ds-eu` and `3ds-jp` (prepared with `toa-prepare` from the merged toolkit), the save files `files/TOA_000` and `files/TOASYS` written; a second process with `continue.txt` on the same `--save-dir` loads slot 1 and stands in the entrance hall with the "A Save" prompt (EU "Save", JP "セーブ", 14 000 frames). 0 faults, no unimplemented service or GPU note in either. US was checked the same way earlier (M18-3ds).

**Real window (verified):** `SDL_VIDEODRIVER=x11 DISPLAY=:0` (XWayland on this desktop), `--window 2`, OpenGL backend on an AMD Radeon RX 7800 XT (radeonsi): the 800x960 window showed the title screen at 70 s (6 765 transfers, about 97 a second), screenshot looked at. The window was open for about 2 minutes on the owner's desktop.

**Audio (partly verified):** with the window the SDL audio stream opened without an error line and the WAV of the DSP mix over 120 s of title and movie has a peak of 16 398, RMS 3 291 and 85 % of the 100 ms blocks above 200; that the PulseAudio server played it audibly was not heard by anyone.

**Gamepad (not verified):** a virtual device was created through `/dev/uinput` (`Virtual X-Box 360 pad`: START, south, left stick x), but nothing shows that SDL opened it: the title was reached either way. Treat gamepad input in a real window as never tested; the mapping is covered only by the dummy-driver unit test `arm11_window`.

**Not done in this pass:** the Windows 3DS run (the Windows box and its scratch folder `w\toa` are in use by another agent's work), field and battle fps, profiling.

## M19-3ds findings (3DS: story past the first save point, partial; US only)

**What was done (US, `tools` main at dac7dc3, `--gpu auto` on SDL's offscreen driver, hand-driven with `--control`, about 145 000 frames in one process after `continue.txt`; screenshots looked at by me, none committed).** The saved hall state loads (`continue.txt`) and the game was played from it for about 38 000 frames (about 30 min of wall time, 85 to 150 display transfers a second in the hall, corridor and rooms). No crash, no `svcBreak`, no unimplemented service or syscall, no GPU "not implemented" note and no shader fault in the exit summary (0 faults, 0 geometry draws).

**Story gate found (the M18-3ds "gate" was misread).** The servant is **Ramdas** (the man in the dark-red coat standing at the hall's window, left of the corridor door). Until Luke has talked to him ("A Talk" shows only when Luke stands at his feet on the raised ledge, in front of the window; about 20 text boxes, then "Another Boring Day" appears as a skit prompt), the north end of the corridor is blocked: a servant says "Master Luke, you have a visitor in the entrance hall" every time Luke reaches the line and Luke does not pass. After the talk the corridor is open: its north door ("A Enter", Luke must stand right in front of it) leads to the gallery with Guy and Pere's Room (prompt on the door), a maid ("Good morning, Master Luke ... Guy refuses to let me clean"), the big centre door to a lounge (dead end, sofas) and a door on the right wall that does not open. The forward replay of `to-save-point.txt` with screenshots (17 frames looked at) shows what the courtyard door is: from the balcony door ("A Enter", frame 54883) Luke arrives **in the corridor at its left wall**, about two thirds up from the hall, i.e. the courtyard door is the lamp door in the left wall of the corridor (the prompt there reads "A Exit", it shows for a short stretch of the wall; I stood on it at the end, did not press A in that run, and did not retry). So the way to Luke's room is: corridor left-wall door, courtyard balcony, the reverse of `to-save-point.txt` frames 22700 to 54883 (stairs, ring, terrace), then Luke's bedroom door.

**Not reached:** Luke's room and the Guy scene, the Drawing Room scene with Van, the courtyard attack, Tataroo Valley, Baticul streets, the field map, any battle. So item 2 (GPU gaps), item 3 (fps in field and battle, profiling) and item 4 (EU/JP on story segments) have **no results**; EU and JP were not run in this pass. Frame rate seen: 85 to 150 transfers a second in the hall, corridor and rooms (load average 3 to 7).

**Method notes.** A background job started from a tool call dies with the call's deadline: run the player as a supervised service. The courtyard route cannot be reversed blindly: the camera changes per area and walls absorb sticks; positions must be checked by screenshot. Frame-timed `--control` output (`control: press A 14901f 18f`) is the record to copy into scripts; no new script is committed because none was replayed from scratch.

**Never tested:** everything listed under "Not reached", EU and JP past the hall, Windows (owned by another agent), audio output, gamepad, real window, stereo, procedural textures, gas, cube maps, clip planes, geometry shader on the real title.
