import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import dump_identify as di  # noqa: E402


def build_iso(path: Path, files: dict[str, bytes], raw: bool):
    """Tiny ISO 9660: flat root plus one level of directories, 2048-byte data in 2048 or 2352 sectors."""
    sectors = {}
    next_lba = 20

    def rec(name, lba, size, isdir):
        n = name.encode() + (b"" if isdir else b";1")
        r = bytearray(33 + len(n))
        r[0] = len(r) + (len(r) & 1)
        r[2:6] = struct.pack("<I", lba)
        r[10:14] = struct.pack("<I", size)
        r[25] = 2 if isdir else 0
        r[32] = len(n)
        r[33:33 + len(n)] = n
        return bytes(r).ljust(r[0], b"\0")

    tree: dict = {}
    for p, content in files.items():
        parts = p.split("/")
        node = tree
        for d in parts[:-1]:
            node = node.setdefault(d, {})
        node[parts[-1]] = content

    def emit(node):
        nonlocal next_lba
        entries = []
        for name, v in node.items():
            if isinstance(v, dict):
                entries.append((name, emit(v), 2048, True))
            else:
                lba = next_lba
                next_lba += (len(v) + 2047) // 2048 or 1
                sectors[lba] = v
                entries.append((name, lba, len(v), False))
        body = b"".join(rec(*e) for e in entries)
        lba = next_lba
        next_lba += 1
        sectors[lba] = body
        return lba

    root_lba = emit(tree)
    pvd = bytearray(2048)
    pvd[0:6] = b"\x01CD001"
    pvd[40:72] = b"TESTVOLUME".ljust(32)
    pvd[156:190] = rec("", root_lba, 2048, True)[:34]
    sectors[16] = bytes(pvd)
    chunks = {}
    for lba, data in sectors.items():
        for i in range(max(1, (len(data) + 2047) // 2048)):
            chunks[lba + i] = data[i * 2048:(i + 1) * 2048].ljust(2048, b"\0")
    out = bytearray()
    for lba in range(next_lba):
        chunk = chunks.get(lba, bytes(2048))
        out += (b"\0" * 24 + chunk + b"\0" * 280) if raw else chunk
    path.write_bytes(bytes(out))


def sfo(entries: dict[str, str]) -> bytes:
    keys = b"".join(k.encode() + b"\0" for k in entries)
    koffs, off = [], 0
    for k in entries:
        koffs.append(off)
        off += len(k) + 1
    vals = b"".join(v.encode() + b"\0" for v in entries.values())
    index, voff = b"", 0
    for (k, v), ko in zip(entries.items(), koffs):
        index += struct.pack("<HHIII", ko, 0x204, len(v) + 1, len(v) + 1, voff)
        voff += len(v) + 1
    keys_off = 20 + len(index)
    data_off = keys_off + len(keys)
    return b"\0PSF" + struct.pack("<IIII", 0x101, keys_off, data_off, len(entries)) + index + keys + vals


def test_psp_iso_reports_encrypted_eboot_and_plain_boot(tmp_path):
    iso = tmp_path / "g.iso"
    build_iso(iso, {
        "PSP_GAME/PARAM.SFO": sfo({"DISC_ID": "ULJS00079", "TITLE": "T"}),
        "PSP_GAME/SYSDIR/EBOOT.BIN": b"~PSP" + b"\0" * 100,
        "PSP_GAME/SYSDIR/BOOT.BIN": b"\x7fELF" + b"\0" * 100,
    }, raw=False)
    info = di.disc_header(iso)
    assert info["platform"] == "psp" and info["disc_id"] == "ULJS00079"
    assert "encrypted" in info["eboot.bin"] and info["boot.bin"] == "plain ELF"


def test_ps1_raw_mode2_image_finds_boot_exe(tmp_path):
    iso = tmp_path / "g.bin"
    build_iso(iso, {
        "SYSTEM.CNF": b"BOOT = cdrom:\\SLPS_017.70;1\r\nTCB = 4\r\n",
        "SLPS_017.70": b"PS-X EXE" + b"\0" * 100,
    }, raw=True)
    info = di.disc_header(iso)
    assert info["platform"] == "ps1" and info["sector_size"] == 2352
    assert info["boot"] == "SLPS_017.70" and info["boot_kind"] == "PS-X EXE"


def test_match_by_sha1():
    rel = [{"id": "x", "dump": [{"name": "n", "kind": "retail", "sha1": "aa"}]}]
    assert di.match({"sha1": "aa"}, rel) == {"release": "x", "dump": "n", "kind": "retail"}
    assert di.match({"sha1": "bb"}, rel) is None


def test_ps2_disc_reports_boot2_executable_and_version(tmp_path):
    iso = tmp_path / "g.iso"
    build_iso(iso, {
        "SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_213.86;1\r\nVER = 1.00\r\nVMODE = NTSC\r\n",
        "SLUS_213.86": b"\x7fELF" + bytes(60),
    }, raw=False)
    info = di.disc_header(iso)
    assert info["platform"] == "ps2" and info["boot"] == "SLUS_213.86"
    assert info["boot_kind"] == "plain ELF" and info["disc_version"] == "1.00"


def build_ncsd(path: Path, flags7: int):
    """NCSD with one NCCH executable partition at media unit 0x20 (0x4000 bytes)."""
    head = bytearray(0x200)
    head[0x100:0x104] = b"NCSD"
    head[0x104:0x108] = struct.pack("<I", 0x40)
    head[0x120:0x128] = struct.pack("<II", 0x20, 0x10)
    ncch = bytearray(0x200)
    ncch[0x100:0x104] = b"NCCH"
    ncch[0x108:0x110] = struct.pack("<Q", 0x0004000000061300)
    ncch[0x150:0x160] = b"CTR-P-AABE".ljust(16, b"\0")
    ncch[0x188 + 7] = flags7
    ncch[0x1A0:0x1A8] = struct.pack("<II", 0x10, 2)  # ExeFS at +0x2000
    ncch[0x1B0:0x1B8] = struct.pack("<II", 0x20, 0x100)
    body = bytearray(0x1E00 + 0xA0)
    body[0x00:0x08] = b"TOA\0\0\0\0\0"  # ExHeader at +0x200: name, flags (bit 0 = .code compressed)
    body[0x0D] = 1
    body[0x1E00:0x1E10] = struct.pack("<8sII", b".code", 0, 1234)
    path.write_bytes(bytes(head).ljust(0x4000, b"\0") + bytes(ncch) + bytes(body))


def test_3ds_cartridge_reports_product_and_encryption(tmp_path):
    img = tmp_path / "g.3ds"
    build_ncsd(img, 0x04)
    info = di.identify(img)
    assert info["platform"] == "3ds" and info["product_code"] == "CTR-P-AABE"
    assert info["title_id"] == "0004000000061300" and info["executable_encrypted"] is False
    assert info["application"] == "TOA" and info["code_compressed"] is True
    assert info["exefs"] == ".code (1234 B)" and info["romfs_size"] == 0x100 * 0x200
    build_ncsd(img, 0x00)
    assert di.ncsd_header(img)["executable_encrypted"] is True and "exefs" not in di.ncsd_header(img)
    assert "ENCRYPTED" in di.ncsd_header(img)["partitions"]
    img.write_bytes(bytes(0x400))
    assert "error" in di.ncsd_header(img)
