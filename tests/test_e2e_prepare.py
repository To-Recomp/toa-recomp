"""toa-prepare end to end with the real tools, on a synthetic PlayStation 2 game: nothing is faked, the compiler is the machine's own
(MSVC on Windows CI, GCC or Clang elsewhere).

PlayStation 2: a synthetic executable (the ELF `e2e_program` of ps2recomp writes: delay slots, likely branches, calls, a jump table, FPU, MMI, VU0)
is put in a small ISO 9660 image, `dumps.toml` and a release config are written for it, and `toa-prepare` runs from the image to the
runner: the real `ps2-gen` is built from the toolkit, translates the executable, the generated C++ is compiled with the runtime, and
the runner starts the program. Skipped unless the environment names the inputs (CI does, with TOA_E2E_REQUIRED=1 so that a missing input fails; see .github/workflows/tests.yml):

    TOA_E2E_ELF      the synthetic executable (ps2recomp: `e2e_program OUT.elf`)
    TOA_E2E_TOOLKIT  a toolkit folder (tools/make_toolkit.py), with ps2recomp/ in it

Nintendo 3DS: a synthetic cartridge (plain NCSD, one NCCH with an uncompressed `.code` of two instructions, `mov r0, #7` and
`svc 3`: ExitProcess(7)) goes through the real `arm11-gen`, the CMake project it writes is built with the machine's compiler and
`3ds-run` must exit with 7. Needs TOA_E2E_TOOLKIT only (the toolkit holds `arm11/`).

and the build tools: CMake and a C++17 compiler.
"""
import hashlib
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_dump_identify import build_iso  # noqa: E402

ELF = os.environ.get("TOA_E2E_ELF")
TOOLKIT = os.environ.get("TOA_E2E_TOOLKIT")

if os.environ.get("TOA_E2E_REQUIRED") and not (ELF and TOOLKIT):  # CI: a missing input is a failure, not a skip
    raise RuntimeError("TOA_E2E_REQUIRED is set but TOA_E2E_ELF and TOA_E2E_TOOLKIT are not")

need_toolkit = pytest.mark.skipif(not TOOLKIT, reason="TOA_E2E_TOOLKIT names the toolkit")
need_ps2 = pytest.mark.skipif(not (ELF and TOOLKIT), reason="TOA_E2E_ELF and TOA_E2E_TOOLKIT name the synthetic game and the toolkit")


def synthetic_3ds(path: Path, product="CTR-P-SYNT") -> None:
    """A plain NCSD cartridge image with one executable NCCH: ExeFS (`.code`, uncompressed), ExHeader, no RomFS."""
    words = [0xE3A00007, 0xEF000003]  # mov r0, #7; svc 3 (ExitProcess)
    text = b"".join(struct.pack("<I", w) for w in words) + struct.pack("<I", 0xE7F000F0) * ((0x1000 - 8) // 4)  # udf padding
    ro, data = bytes([0x11]) * 0x100, bytes([0x22]) * 0x100
    code = text + ro.ljust(0x1000, b"\0") + data.ljust(0x1000, b"\0")
    sha = lambda b: hashlib.sha256(b).digest()  # noqa: E731
    icon = bytes([0x77]) * 100
    exefs = bytearray(0x200)
    for idx, (name, off, blob) in enumerate([(b".code", 0, code), (b"icon", (len(code) + 0x1FF) // 0x200 * 0x200, icon)]):
        exefs[16 * idx:16 * idx + 8] = name.ljust(8, b"\0")
        struct.pack_into("<II", exefs, 16 * idx + 8, off, len(blob))
        exefs[0x1E0 - 32 * idx:0x1E0 - 32 * idx + 32] = sha(blob)
    exefs += code
    exefs += bytes(0x200 + (len(code) + 0x1FF) // 0x200 * 0x200 - len(exefs)) + icon
    exefs += bytes(-len(exefs) % 0x200)
    exefs_at = 0x1000
    ncch = bytearray(exefs_at) + exefs
    # ExHeader at 0x200: name, flags (bit 0 compressed: 0), text/ro/data segments (address, pages, bytes), bss, save size, program id
    ncch[0x200:0x205] = b"SYNTH"
    struct.pack_into("<IIII", ncch, 0x200 + 0x10, 0x100000, 1, len(text), 0x4000)
    struct.pack_into("<III", ncch, 0x200 + 0x20, 0x101000, 1, len(ro))
    struct.pack_into("<IIII", ncch, 0x200 + 0x30, 0x102000, 1, len(data), 0x2345)
    struct.pack_into("<Q", ncch, 0x200 + 0x1C0, 0x80000)
    struct.pack_into("<Q", ncch, 0x200 + 0x200, 0x0004000000012300)
    ncch[0x100:0x104] = b"NCCH"
    struct.pack_into("<I", ncch, 0x104, len(ncch) // 0x200)
    struct.pack_into("<QQ", ncch, 0x108, 0x0004000000012300, 0)
    struct.pack_into("<Q", ncch, 0x118, 0x0004000000012300)
    ncch[0x150:0x150 + len(product)] = product.encode()
    struct.pack_into("<I", ncch, 0x180, 0x400)
    ncch[0x188 + 5] = 2  # executable
    ncch[0x188 + 7] = 4  # no encryption
    struct.pack_into("<II", ncch, 0x1A0, exefs_at // 0x200, len(exefs) // 0x200)
    head = bytearray(0x4000)
    head[0x100:0x104] = b"NCSD"
    struct.pack_into("<II", head, 0x120, 0x4000 // 0x200, len(ncch) // 0x200)
    struct.pack_into("<I", head, 0x104, (0x4000 + len(ncch)) // 0x200)
    path.write_bytes(bytes(head) + bytes(ncch))


@need_toolkit
def test_prepare_and_run_synthetic_3ds_game(tmp_path):
    img = tmp_path / "synthetic.3ds"
    synthetic_3ds(img)
    sha1 = hashlib.sha1(img.read_bytes()).hexdigest()
    dumps = tmp_path / "dumps.toml"
    dumps.write_text(
        f'format = 1\n[[release]]\nid = "3ds-us"\nplatform = "nintendo-3ds"\ntitle = "Synthetic"\nstatus = "alpha"\n'
        f'[[release.dump]]\nname = "synthetic.3ds"\nkind = "retail"\nsha1 = "{sha1}"\n',
        encoding="utf-8",
    )
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "3ds-us.toml").write_text('release = "3ds-us"\nproduct_code = "CTR-P-SYNT"\ntitle_id = "0004000000012300"\n\n[executable]\npartition = 0\n', encoding="utf-8")
    data = tmp_path / "data folder é"
    r = subprocess.run([sys.executable, str(ROOT / "packaging" / "toa-prepare"), str(img), "--data", str(data), "--dumps", str(dumps), "--config-dir", str(cfg),
                        "--toolkit", TOOLKIT, "--sdl", "off", "--release", "3ds-us", "--jobs", "2"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3000)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    exe = data / "bin" / ("3ds-run.exe" if os.name == "nt" else "3ds-run")
    run = subprocess.run([str(exe), str(data / "game" / "title.cxi"), "--timeout", "30"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=data)
    assert run.returncode == 7, (run.returncode, run.stdout[-1000:], run.stderr[-1000:])  # ExitProcess(7)


@need_ps2
def test_prepare_and_run_synthetic_ps2_game(tmp_path):
    iso = tmp_path / "synthetic.iso"
    build_iso(iso, {"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_213.86;1\r\nVER = 1.00\r\n", "SLUS_213.86": Path(ELF).read_bytes()}, raw=False)
    sha1 = hashlib.sha1(iso.read_bytes()).hexdigest()
    dumps = tmp_path / "dumps.toml"
    dumps.write_text(
        f'format = 1\n[[release]]\nid = "ps2-us"\nplatform = "playstation-2"\ntitle = "Synthetic"\nstatus = "alpha"\n'
        f'[[release.dump]]\nname = "synthetic.iso"\nkind = "retail"\nsha1 = "{sha1}"\n',
        encoding="utf-8",
    )
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "ps2-us.toml").write_text('release = "ps2-us"\nserial = "SYNTH-00000"\n\n[executable]\npath = "SLUS_213.86"\n', encoding="utf-8")

    data = tmp_path / "data folder é"  # a space and an accent: the paths a player has
    cmd = [sys.executable, str(ROOT / "packaging" / "toa-prepare"), str(iso), "--data", str(data), "--dumps", str(dumps), "--config-dir", str(cfg),
           "--toolkit", TOOLKIT, "--sdl", "off", "--release", "ps2-us", "--jobs", "2"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3000)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert "result ready" in r.stdout
    assert (data / "prepared.ok").is_file()

    exe = data / "bin" / ("game_run.exe" if os.name == "nt" else "game_run")
    assert exe.is_file()
    # The runner starts the translated program from the image's boot executable and prints the result area (--peek) when the program ends:
    # the values ps2recomp's own end-to-end test (tests/e2e_run.cpp) expects, now from code this machine's compiler built through toa-prepare.
    run = subprocess.run([str(exe), str(data / "game" / "SLUS_213.86"), "--iso", str(data / "game" / "disc.iso"), "--peek", "0x200000", "16", "--headless", "--timeout", "60"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=data)
    assert run.returncode == 0, run.stderr[-2000:]
    assert "program ended, exit code 0" in run.stdout
    words = []
    for line in run.stderr.splitlines():
        if line.startswith("0x00200"):
            words += [int(w, 16) for w in line.split(":", 1)[1].split()]
    assert words == [55, 0xFFFFFFFF, 11, 10, 42, 100, 200, 300, 0xFFFFFFFF, 7, 0x55443322, 42, 16, 120, 16, 10], words
