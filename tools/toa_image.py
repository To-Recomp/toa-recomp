#!/usr/bin/env python3
"""Recognise and unpack the player's game image for `toa-prepare` (see docs/PREPARE.md).

Reads only; there is no decryption code here and there never will be. A 3DS image whose executable partition is
encrypted is refused with the collection's message. Nothing from an image is ever written inside a repository: the
callers pass a folder of the player's instance.

    PS2   a plain ISO 9660 DVD image (`.iso`); CHD is recognised and refused (convert it with `chdman extractdvd`).
    3DS   a plain (NoCrypto) NCSD, `.3ds` or `.cci`.
"""
from __future__ import annotations

import hashlib
import os
import struct
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import dump_identify as di

CHUNK = 1 << 22
Progress = Callable[[int, int], None]  # done, total (bytes)

ENCRYPTED_3DS = (
    "this cartridge image is encrypted (the NoCrypto flag of its executable partition is not set). toa-prepare has no "
    "decryption code and never will: decrypt your own cartridge dump on your own machine with a third-party tool and "
    "give the decrypted .3ds/.cci instead"
)
CHD_HELP = (
    "CHD images are not read. Convert it to a plain ISO with MAME's tool, on your own machine: "
    "`chdman extractdvd -i game.chd -o game.iso`, then give the .iso"
)


class PrepareError(Exception):
    """A failure with an exit code (docs/PREPARE.md, 'Exit codes') and a message for the player."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Cancelled(Exception):
    pass


@dataclass
class Identified:
    platform: str  # "ps2" | "3ds"
    release: dict  # the [[release]] of dumps.toml
    dump: dict  # the [[release.dump]]
    info: dict  # facts read from the file
    sha1: str
    size: int
    path: Path

    @property
    def release_id(self) -> str:
        return self.release["id"]


def sniff(path: Path) -> str:
    """What the file is, from its content: `ps2`, `3ds`, `chd`, or `other`."""
    with path.open("rb") as f:
        head = f.read(8)
        if head == b"MComprHD":
            return "chd"
        f.seek(0x100)
        if f.read(4) == b"NCSD":
            return "3ds"
        f.seek(16 * 2048 + 1)
        if f.read(5) == b"CD001":
            return "ps2"
        f.seek(16 * 2352 + 25)
        if f.read(5) == b"CD001" or (f.seek(16 * 2352 + 17) and f.read(5) == b"CD001"):
            return "ps2"
    return "other"


def sha1_file(path: Path, progress: Progress | None = None, cancel: Callable[[], bool] | None = None) -> str:
    h = hashlib.sha1()
    total, done = path.stat().st_size, 0
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
            done += len(chunk)
            if cancel and cancel():
                raise Cancelled()
            if progress:
                progress(done, total)
    return h.hexdigest()


def load_dumps(path: Path) -> list[dict]:
    with path.open("rb") as f:
        return tomllib.load(f).get("release", [])


def load_release_config(config_dir: Path, release_id: str) -> dict:
    p = config_dir / f"{release_id}.toml"
    try:
        with p.open("rb") as f:
            return tomllib.load(f)
    except OSError as e:
        raise PrepareError(7, f"no per-release configuration for {release_id}: {p} ({e.strerror})") from e


def known_summary(releases: list[dict]) -> str:
    return "; ".join(f"{r['id']}: " + ", ".join(d["name"] for d in r.get("dump", [])) for r in releases)


def identify_image(
    path: Path,
    releases: list[dict],
    progress: Progress | None = None,
    cancel: Callable[[], bool] | None = None,
) -> Identified:
    """Look at the image, refuse what cannot be used, then match its SHA-1 against `dumps.toml`.

    The refusals come before the hash so that the player does not wait for 4 GB to be read to be told no."""
    if not path.is_file():
        raise PrepareError(3, f"{path}: no such file")
    ext = path.suffix.lower()
    if ext in (".cia", ".3dsx", ".cxi", ".app"):
        raise PrepareError(3, f"{path.name}: a {ext} file is not a cartridge image; give the .3ds or .cci dump of the cartridge")
    if ext in (".zip", ".7z", ".rar", ".gz", ".xz"):
        raise PrepareError(3, f"{path.name}: an archive; unpack the image first and give the .iso/.3ds/.cci inside")
    kind = sniff(path)
    if kind == "chd":
        raise PrepareError(3, f"{path.name}: {CHD_HELP}")
    if kind == "3ds":
        info = di.ncsd_header(path)
        info.update({"file": str(path)})
        if "error" in info:
            raise PrepareError(3, f"{path.name}: {info['error']}")
        if "product_code" not in info:
            raise PrepareError(3, f"{path.name}: partition 0 of the cartridge image is not an NCCH executable")
        if info.get("executable_encrypted"):
            raise PrepareError(3, f"{path.name}: {ENCRYPTED_3DS}")
        platform = "3ds"
    elif kind == "ps2":
        try:
            info = di.disc_header(path)
        except (ValueError, OSError, struct.error) as e:
            raise PrepareError(3, f"{path.name}: cannot read it as a disc image ({e})") from e
        if info.get("platform") != "ps2":
            raise PrepareError(3, f"{path.name}: a disc image, but not a PlayStation 2 one (platform: {info.get('platform')})")
        platform = "ps2"
    else:
        raise PrepareError(3, f"{path.name}: not a PlayStation 2 ISO or a Nintendo 3DS .3ds/.cci image")
    size = path.stat().st_size
    info["size"] = size
    digest = sha1_file(path, progress, cancel)
    info["sha1"] = digest
    hit = di.match(info, releases)
    if hit is None:
        facts = info.get("boot") or info.get("product_code") or "?"
        raise PrepareError(
            3,
            f"{path.name} is not a known dump (SHA-1 {digest}, {size} bytes, {facts}). Known: {known_summary(releases)}. "
            "A trimmed, patched or re-mastered image will not do; use an unmodified dump",
        )
    release = next(r for r in releases if r["id"] == hit["release"])
    dump = next(d for d in release["dump"] if d["name"] == hit["dump"])
    return Identified(platform, release, dump, info, digest, size, path)


# -- extraction ---------------------------------------------------------------------------------------------------


def copy_range(src: Path, dst: Path, offset: int, length: int, progress: Progress | None, cancel: Callable[[], bool] | None):
    """Copies `length` bytes of `src` from `offset` to a new file `dst`, written under `dst.partial` and renamed.

    Uses copy_file_range where the platform has it (a reflink on file systems that support one)."""
    tmp = dst.with_name(dst.name + ".partial")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    done = 0
    try:
        with src.open("rb") as fi, tmp.open("wb") as fo:
            fast = hasattr(os, "copy_file_range")
            fi.seek(offset)
            while done < length:
                n = min(CHUNK * 16, length - done)
                if cancel and cancel():
                    raise Cancelled()
                if fast:
                    try:
                        # the destination offset is the file position, which the call advances
                        got = os.copy_file_range(fi.fileno(), fo.fileno(), n, offset + done)
                        if got == 0:
                            break
                        done += got
                        if progress:
                            progress(done, length)
                        continue
                    except OSError:
                        fast = False
                        fo.flush()
                        fi.seek(offset + done)
                        fo.seek(done)
                data = fi.read(min(n, CHUNK))
                if not data:
                    break
                fo.write(data)
                done += len(data)
                if progress:
                    progress(done, length)
        if done != length:
            raise PrepareError(8, f"{src.name}: short read, wanted {length} bytes from offset {offset}, got {done}")
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def link_or_copy(src: Path, dst: Path, link: bool, progress: Progress | None, cancel: Callable[[], bool] | None):
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    if link:
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, dst)
            return "hardlink"
        except OSError:
            try:
                os.symlink(src.resolve(), dst)
                return "symlink"
            except OSError as e:
                raise PrepareError(8, f"--link: cannot link {src} to {dst}: {e.strerror}") from e
    copy_range(src, dst, 0, src.stat().st_size, progress, cancel)
    return "copy"


def extract_ps2(ident: Identified, cfg: dict, game_dir: Path, link: bool, progress: Progress | None, cancel) -> dict:
    """The disc image into `game_dir/disc.iso` (what the runner reads at run time) and the boot executable next to it.

    The runner reads the whole disc by sector (the game streams its CRI archives), so the image itself is the data
    the runner needs; the overlays and the executable are read from it again by `ps2-gen`."""
    exe = cfg.get("executable", {}).get("path")
    if not exe:
        raise PrepareError(7, f"config/{ident.release_id}.toml has no [executable] path")
    if ident.info.get("boot") != exe:
        raise PrepareError(3, f"{ident.path.name} boots {ident.info.get('boot')}, but {ident.release_id} expects {exe}")
    iso = di.Iso9660(ident.path)
    try:
        data = iso.read_file(exe)
    finally:
        iso.f.close()
    if data is None or data[:4] != b"\x7fELF":
        raise PrepareError(8, f"{exe} cannot be read from {ident.path.name} or is not a plain ELF executable")
    game_dir.mkdir(parents=True, exist_ok=True)
    elf = game_dir / exe
    tmp = elf.with_name(elf.name + ".partial")
    tmp.write_bytes(data)
    os.replace(tmp, elf)
    how = link_or_copy(ident.path, game_dir / "disc.iso", link, progress, cancel)
    return {"disc": "disc.iso", "executable": exe, "executable_bytes": len(data), "disc_how": how}


def ncch_partition0(path: Path) -> tuple[int, int, str]:
    """(offset, size, product code) of the executable NCCH, partition 0 of a plain NCSD."""
    with path.open("rb") as f:
        head = f.read(0x200)
        if head[0x100:0x104] != b"NCSD":
            raise PrepareError(3, f"{path.name}: not an NCSD image")
        off, size = struct.unpack_from("<II", head, 0x120)
        if not size:
            raise PrepareError(3, f"{path.name}: partition 0 is empty")
        f.seek(off * 0x200)
        h = f.read(0x200)
    if h[0x100:0x104] != b"NCCH":
        raise PrepareError(3, f"{path.name}: partition 0 is not an NCCH")
    if not h[0x188 + 7] & 4:
        raise PrepareError(3, f"{path.name}: {ENCRYPTED_3DS}")
    product = h[0x150:0x160].rstrip(b"\0").decode("ascii", "replace")
    return off * 0x200, size * 0x200, product


def extract_3ds(ident: Identified, cfg: dict, game_dir: Path, progress: Progress | None, cancel) -> dict:
    """Partition 0 of the cartridge (the game: ExeFS and RomFS) as a stand-alone `.cxi`, without the 2 GiB image's
    padding and without the update partition (the recompiler and `3ds-run` read partition 0 only)."""
    off, size, product = ncch_partition0(ident.path)
    want = cfg.get("product_code")
    if want and want != product:
        raise PrepareError(3, f"{ident.path.name} is {product}, but {ident.release_id} expects {want}")
    out = game_dir / "title.cxi"
    copy_range(ident.path, out, off, size, progress, cancel)
    with out.open("rb") as f:
        f.seek(0x100)
        if f.read(4) != b"NCCH":
            out.unlink(missing_ok=True)
            raise PrepareError(8, "the extracted partition does not start with an NCCH header")
    return {"image": "title.cxi", "bytes": size, "product_code": product}
