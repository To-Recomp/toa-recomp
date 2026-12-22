"""Recognition, refusal and extraction of the player's image (synthetic images only, no game data)."""
import hashlib
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import toa_image as ti  # noqa: E402
from test_dump_identify import build_iso, build_ncsd  # noqa: E402

PS2_FILES = {
    "SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_213.86;1\r\nVER = 1.00\r\n",
    "SLUS_213.86": b"\x7fELF" + bytes(range(256)) * 40,
    "TO7ROOT.CVM": b"cvm" * 5000,
}


def releases_for(path: Path, rid: str, name: str = "x.iso", kind: str = "retail") -> list[dict]:
    sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
    return [{"id": rid, "title": "T", "dump": [{"name": name, "kind": kind, "sha1": sha1}]}]


@pytest.fixture
def ps2_iso(tmp_path):
    p = tmp_path / "game.iso"
    build_iso(p, PS2_FILES, raw=False)
    return p


def test_ps2_iso_is_identified_by_sha1(ps2_iso):
    ident = ti.identify_image(ps2_iso, releases_for(ps2_iso, "ps2-us"))
    assert ident.platform == "ps2" and ident.release_id == "ps2-us"
    assert ident.dump["kind"] == "retail" and ident.size == ps2_iso.stat().st_size
    assert ident.info["boot"] == "SLUS_213.86"


def test_undub_is_recognised_as_its_release(ps2_iso):
    ident = ti.identify_image(ps2_iso, releases_for(ps2_iso, "ps2-us", "undub.iso", "undub"))
    assert ident.release_id == "ps2-us" and ident.dump["kind"] == "undub"


def test_unknown_image_is_refused_with_its_hash(ps2_iso):
    other = [{"id": "ps2-us", "dump": [{"name": "k.iso", "kind": "retail", "sha1": "0" * 40}]}]
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(ps2_iso, other)
    assert e.value.code == 3
    assert hashlib.sha1(ps2_iso.read_bytes()).hexdigest() in e.value.message and "k.iso" in e.value.message


def test_encrypted_3ds_is_refused_before_hashing(tmp_path):
    img = tmp_path / "g.3ds"
    build_ncsd(img, 0x00)
    called = []
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(img, [], progress=lambda d, t: called.append(d))
    assert e.value.code == 3 and "encrypted" in e.value.message and "decrypt" in e.value.message
    assert "third-party" in e.value.message
    assert not called  # refused from the header, the image was not read through


def test_decrypted_3ds_is_identified(tmp_path):
    img = tmp_path / "g.3ds"
    build_ncsd(img, 0x04)
    ident = ti.identify_image(img, releases_for(img, "3ds-us", "g.3ds"))
    assert ident.platform == "3ds" and ident.info["product_code"] == "CTR-P-AABE"


@pytest.mark.parametrize("suffix,word", [(".cia", "cartridge image"), (".zip", "archive"), (".7z", "archive")])
def test_wrong_kinds_of_files_are_refused(tmp_path, suffix, word):
    p = tmp_path / ("g" + suffix)
    p.write_bytes(b"x" * 100)
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(p, [])
    assert e.value.code == 3 and word in e.value.message


def test_chd_is_recognised_and_refused_with_the_conversion(tmp_path):
    p = tmp_path / "g.chd"
    p.write_bytes(b"MComprHD" + bytes(200))
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(p, [])
    assert "chdman extractdvd" in e.value.message


def test_a_ps1_disc_is_not_accepted(tmp_path):
    p = tmp_path / "g.bin"
    build_iso(p, {"SYSTEM.CNF": b"BOOT = cdrom:\\SLPS_017.70;1\r\n", "SLPS_017.70": b"PS-X EXE" + bytes(50)}, raw=False)
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(p, [])
    assert "not a PlayStation 2" in e.value.message


def test_random_file_is_not_an_image(tmp_path):
    p = tmp_path / "g.iso"
    p.write_bytes(bytes(10000))
    with pytest.raises(ti.PrepareError) as e:
        ti.identify_image(p, [])
    assert e.value.code == 3 and "not a PlayStation 2 ISO" in e.value.message


CFG = {"executable": {"path": "SLUS_213.86"}}


def test_extract_ps2_keeps_the_disc_and_the_executable(tmp_path, ps2_iso):
    ident = ti.identify_image(ps2_iso, releases_for(ps2_iso, "ps2-us"))
    seen = []
    info = ti.extract_ps2(ident, CFG, tmp_path / "game", False, lambda d, t: seen.append((d, t)), None)
    assert (tmp_path / "game" / "disc.iso").read_bytes() == ps2_iso.read_bytes()
    assert (tmp_path / "game" / "SLUS_213.86").read_bytes() == PS2_FILES["SLUS_213.86"]
    assert info["disc_how"] == "copy" and seen and seen[-1][0] == seen[-1][1]
    assert not list((tmp_path / "game").glob("*.partial"))


def test_extract_ps2_link_mode_does_not_copy(tmp_path, ps2_iso):
    ident = ti.identify_image(ps2_iso, releases_for(ps2_iso, "ps2-us"))
    info = ti.extract_ps2(ident, CFG, tmp_path / "game", True, None, None)
    disc = tmp_path / "game" / "disc.iso"
    assert info["disc_how"] in ("hardlink", "symlink")
    assert disc.read_bytes() == ps2_iso.read_bytes()
    assert os.path.samefile(disc, ps2_iso)


def test_extract_ps2_refuses_another_boot_executable(tmp_path, ps2_iso):
    ident = ti.identify_image(ps2_iso, releases_for(ps2_iso, "ps2-us"))
    with pytest.raises(ti.PrepareError) as e:
        ti.extract_ps2(ident, {"executable": {"path": "SLPS_255.86"}}, tmp_path / "g", False, None, None)
    assert e.value.code == 3 and "SLPS_255.86" in e.value.message


def test_extract_ps2_refuses_an_executable_that_is_not_elf(tmp_path):
    iso = tmp_path / "g.iso"
    build_iso(iso, {**PS2_FILES, "SLUS_213.86": b"~PSP" + bytes(100)}, raw=False)
    ident = ti.identify_image(iso, releases_for(iso, "ps2-us"))
    with pytest.raises(ti.PrepareError) as e:
        ti.extract_ps2(ident, CFG, tmp_path / "g", False, None, None)
    assert e.value.code == 8


def test_extract_3ds_writes_partition_zero_only(tmp_path):
    img = tmp_path / "g.3ds"
    build_ncsd(img, 0x04)
    raw = img.read_bytes()
    ident = ti.identify_image(img, releases_for(img, "3ds-us", "g.3ds"))
    info = ti.extract_3ds(ident, {"product_code": "CTR-P-AABE"}, tmp_path / "game", None, None)
    out = (tmp_path / "game" / "title.cxi").read_bytes()
    assert out == raw[0x4000:0x4000 + 0x10 * 0x200] and out[0x100:0x104] == b"NCCH"
    assert info["bytes"] == len(out) and info["product_code"] == "CTR-P-AABE"


def test_extract_3ds_refuses_another_product(tmp_path):
    img = tmp_path / "g.3ds"
    build_ncsd(img, 0x04)
    ident = ti.identify_image(img, releases_for(img, "3ds-us", "g.3ds"))
    with pytest.raises(ti.PrepareError) as e:
        ti.extract_3ds(ident, {"product_code": "CTR-P-AABJ"}, tmp_path / "game", None, None)
    assert e.value.code == 3 and "CTR-P-AABJ" in e.value.message


def test_copy_range_copies_the_requested_bytes_and_cleans_up_on_cancel(tmp_path):
    src = tmp_path / "s.bin"
    data = os.urandom(300_000)
    src.write_bytes(data)
    dst = tmp_path / "out" / "d.bin"
    ti.copy_range(src, dst, 1000, 250_000, None, None)
    assert dst.read_bytes() == data[1000:251_000]
    dst2 = tmp_path / "out" / "e.bin"
    with pytest.raises(ti.Cancelled):
        ti.copy_range(src, dst2, 0, 300_000, None, lambda: True)
    assert not dst2.exists() and not list((tmp_path / "out").glob("e.bin*"))


def test_short_source_is_an_error_not_a_truncated_file(tmp_path):
    src = tmp_path / "s.bin"
    src.write_bytes(b"x" * 100)
    with pytest.raises(ti.PrepareError):
        ti.copy_range(src, tmp_path / "d.bin", 0, 1000, None, None)
    assert not (tmp_path / "d.bin").exists()
