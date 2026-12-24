#!/usr/bin/env python3
"""toa-prepare: build Tales of the Abyss on this computer from the player's own game image (docs/PREPARE.md).

    toa-prepare IMAGE --data DIR [--release ID] [--jobs N] [--resume] [--link] [--sdl system|fetch|off]
    toa-prepare --data DIR --resume          rebuild from the files kept in DIR, no image needed
    toa-prepare --data DIR --check           exit 0 if DIR is up to date, 10 if not

IMAGE is a PlayStation 2 ISO (retail or the USA undub) or a decrypted Nintendo 3DS `.3ds`/`.cci`; which release it is
(`ps2-us`, `ps2-jp`, `3ds-us`, `3ds-jp`, `3ds-eu`) is read from the image and checked against `dumps.toml`.

The stages (progress lines on stdout, details in DIR/logs/prepare.log):

    verify     identify the image by SHA-1; refuse what cannot be used (encrypted 3DS, CHD, unknown dumps)
    extract    keep what the runner reads at run time in DIR/game (PS2: the disc image and boot executable; 3DS: the game partition)
    generator  build the code generator (`ps2-gen` / `arm11-gen`) from the toolkit's sources
    generate   translate the executable (and overlays) into C++ in DIR/generated
    compile    build the game runner with the toolkit's runtime into DIR/bin
    finalize   write DIR/prepare.json (how to start the game)

Nothing derived from a game leaves DIR. Exit codes: 0 ready, 1 unexpected, 2 usage, 3 image refused, 4 disk space,
5 compiler failed, 6 generator failed, 7 tools missing, 8 extraction failed, 9 already running, 10 --check: stale, 130 cancelled.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ps2_config  # noqa: E402
import toa_image as ti  # noqa: E402
from toa_image import Cancelled, PrepareError  # noqa: E402

VERSION = "0.1.0"
LAYOUT = 1  # bump when the contents of DIR/game change
ROOT = HERE.parent  # the repository, or the release folder (it has tools/, config/, dumps.toml next to each other)
STAGES = [
    ("verify", "Checking the game image", 0.12),
    ("extract", "Copying the game files", 0.12),
    ("generator", "Building the code generator", 0.04),
    ("generate", "Translating the game executable", 0.06),
    ("compile", "Compiling the game (this takes a while)", 0.65),
    ("finalize", "Finishing", 0.01),
]
# Releases tested through this program from the image to the title screen carry status alpha in dumps.toml.
TESTED = {"alpha", "beta", "stable"}
RUNNERS = {"ps2": ("game_run", "ps2recomp"), "3ds": ("3ds-run", "arm11")}


def sha(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest() if path.is_file() else ""


def exe_name(base: str) -> str:
    return base + (".exe" if os.name == "nt" else "")


# -- reporting, cancellation, child processes ---------------------------------------------------------------------


class Reporter:
    """The launcher's line protocol on stdout (one flushed line each); everything else goes to the log."""

    def __init__(self, log: Path | None = None):
        self.log = log.open("a", encoding="utf-8", errors="replace") if log else None
        self.base, self.span = 0.0, 0.0
        self._last_pct = -1

    def line(self, text: str):
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        self.note(text)

    def note(self, text: str):
        if self.log:
            self.log.write(text + "\n")
            self.log.flush()

    def start(self, sid: str, idx: int, total: int, title: str, base: float, span: float):
        self.base, self.span, self._last_pct = base, span, -1
        self.line(f"stage-start {sid} {idx}/{total} {title}")
        self.line(f"progress {base:.3f} {title}")

    def progress(self, sid: str, done: int, total: int, text: str):
        if total <= 0:
            return
        pct = int(100 * done / total)
        if pct == self._last_pct:
            return
        self._last_pct = pct
        self.line(f"stage-progress {sid} {done}/{total} {text}")
        self.line(f"progress {self.base + self.span * done / total:.3f} {text}")

    def end(self, sid: str, status: str, seconds: float):
        self.line(f"stage-end {sid} {status} {seconds:.1f}")


class Cancel:
    """SIGINT/SIGTERM (Ctrl+C, Ctrl+Break, the launcher's cancel) or a `--cancel-file` that appears."""

    def __init__(self, cancel_file: Path | None):
        self.file, self.flag = cancel_file, False
        self.proc: subprocess.Popen | None = None
        names = ["SIGINT", "SIGTERM"] + (["SIGBREAK"] if os.name == "nt" else [])
        for n in names:
            try:
                signal.signal(getattr(signal, n), self._on_signal)
            except (ValueError, OSError):  # not the main thread (tests)
                pass

    def _on_signal(self, *_):
        self.flag = True

    def __call__(self) -> bool:
        if not self.flag and self.file and self.file.exists():
            self.flag = True
        return self.flag


def kill_tree(proc: subprocess.Popen):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _die_with_parent():  # Linux: the child gets SIGTERM if toa-prepare is killed
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)
    except Exception:
        pass


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None,
    rep: Reporter,
    cancel: Cancel,
    on_line: Callable[[str], None] | None = None,
    env: dict | None = None,
) -> tuple[int, str]:
    """Runs a child in its own process group; its output goes to the log (and `on_line`). Returns (code, tail)."""
    rep.note("$ " + " ".join(shlex.quote(c) for c in cmd))
    kw: dict = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
        if sys.platform.startswith("linux"):
            kw["preexec_fn"] = _die_with_parent
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env={**os.environ, **(env or {})}, **kw,
        )
    except OSError as e:
        raise PrepareError(7, f"cannot run {cmd[0]}: {e.strerror or e}") from e
    cancel.proc = proc
    tail: list[str] = []

    def reader():
        assert proc.stdout
        for raw in proc.stdout:
            text = raw.rstrip("\r\n")
            rep.note(text)
            tail.append(text)
            del tail[:-30]
            if on_line:
                on_line(text)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    while True:
        try:
            proc.wait(0.1)
            break
        except subprocess.TimeoutExpired:
            if cancel():
                kill_tree(proc)
                t.join(2)
                raise Cancelled()
    t.join()
    cancel.proc = None
    return proc.returncode, "\n".join(tail)


# -- the machine ----------------------------------------------------------------------------------------------------


def available_memory() -> int:
    if os.name == "nt":
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "ave")]

        ms = MS()
        ms.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return ms.ap
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return 8 << 30


def default_jobs() -> int:
    """min(cores, available memory / 1.5 GB): the largest generated file needs about that much per compiler."""
    return max(1, min(os.cpu_count() or 1, available_memory() // (1500 << 20)))


# The deepest path of a build under DIR (a fetched SDL: DIR/build/game/_deps/sdl2-build/CMakeFiles/SDL2-static.dir/src/video/windows/...) is
# about 130 characters longer than DIR; Windows tools stop at 260 (MAX_PATH) unless the machine has long paths enabled.
WINDOWS_PATH_BUDGET = 260 - 135


def long_path_warning(data: Path, windows: bool = os.name == "nt") -> str | None:
    n = len(str(data.resolve()))
    if windows and n > WINDOWS_PATH_BUDGET:
        return (
            f"the folder {data} is {n} characters long: the build inside it may exceed the 260 characters Windows tools accept; "
            f"use a shorter --data folder (about {WINDOWS_PATH_BUDGET} characters at most) or enable long paths in Windows"
        )
    return None


def free_space(path: Path) -> int:
    p = path
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free


# -- the toolkit ----------------------------------------------------------------------------------------------------


def find_toolkit(explicit: str | None, platform: str) -> Path:
    """The folder holding the runtime sources: `ps2recomp/` (PS2) or `arm11/` (3DS). Release: `<root>/toolkit`,
    made by tools/make_toolkit.py. Development: `--toolkit`, $TOA_TOOLKIT, or sibling checkouts."""
    sub = RUNNERS[platform][1]
    cands: list[tuple[Path, Path]] = []
    if explicit:
        cands.append((Path(explicit), Path(explicit) / sub))
    if os.environ.get("TOA_TOOLKIT"):
        cands.append((Path(os.environ["TOA_TOOLKIT"]), Path(os.environ["TOA_TOOLKIT"]) / sub))
    cands.append((ROOT / "toolkit", ROOT / "toolkit" / sub))
    for p in list(ROOT.parents)[:4]:
        cands.append((p, p / "ps2recomp" if platform == "ps2" else p / "tools" / "arm11"))
    for base, src in cands:
        if (src / "CMakeLists.txt").is_file():
            return src
        if explicit and base == Path(explicit):
            raise PrepareError(7, f"--toolkit {explicit}: no {sub}/CMakeLists.txt in it")
    raise PrepareError(
        7,
        f"the {sub} sources are not here. A release carries them in toolkit/; from a repository checkout give --toolkit DIR "
        f"(made by tools/make_toolkit.py) or check out {'ps2recomp' if platform == 'ps2' else 'tools'} next to this repository",
    )


def fingerprint_tree(src: Path) -> str:
    """A stamp of the toolkit's sources: its toolkit.json when it has one, else sizes and times of the files."""
    meta = src.parent / "toolkit.json"
    if meta.is_file():
        return file_sha(meta)
    h = hashlib.sha1()
    skip = {".git", "build", "docs", "tests", "node_modules", "__pycache__"}
    for dirpath, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        for name in sorted(files):
            st = (Path(dirpath) / name).stat()
            h.update(f"{Path(dirpath, name).relative_to(src).as_posix()}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


@dataclass
class Tools:
    cmake: list[str]
    cxx: str | None
    generator: list[str] = field(default_factory=list)  # -G args
    gen_cmd: list[str] | None = None  # override: the code generator command
    multi_config: bool = False

    def build_args(self) -> list[str]:
        return ["--config", "Release"] if self.multi_config else []


def split_cmd(text: str) -> list[str]:
    """A command line given as one string: `"zig c++"`, `"C:\\Program Files\\CMake\\bin\\cmake.exe"` (double quotes group)."""
    if os.name != "nt":
        return shlex.split(text)
    return [t[1:-1] if len(t) > 1 and t[0] == t[-1] == '"' else t for t in shlex.split(text, posix=False)]


def find_tools(args, platform: str) -> Tools:
    cmake = split_cmd(args.cmake) if args.cmake else ([shutil.which("cmake")] if shutil.which("cmake") else [])
    if not cmake or not cmake[0]:
        raise PrepareError(
            7,
            "CMake (3.20 or later) is not installed. Install it with a C++17 compiler: Linux `apt install cmake ninja-build g++` "
            "(or your distribution's equivalent); Windows: Visual Studio Build Tools with the C++ workload (it includes CMake), or CMake and Ninja with LLVM-MinGW on PATH",
        )
    cxx = args.cxx or os.environ.get("CXX")
    gen: list[str] = []
    multi = False
    if not os.environ.get("CMAKE_GENERATOR"):
        if shutil.which("ninja"):
            gen = ["-G", "Ninja"]
        elif os.name == "nt":
            multi = True
    gen_cmd = None
    override = args.ps2_gen if platform == "ps2" else args.arm11_gen
    if override:
        gen_cmd = split_cmd(override)
    return Tools(cmake, cxx, gen, gen_cmd, multi)


def cmake_flags(tools: Tools) -> list[str]:
    out = ["-DCMAKE_BUILD_TYPE=Release"] + tools.generator
    if tools.cxx:
        out.append(f"-DCMAKE_CXX_COMPILER={tools.cxx}")
    return out


def check_configure_failure(code: int, tail: str, what: str):
    if code == 0:
        return
    if "CMAKE_CXX_COMPILER" in tail and ("not set" in tail or "No CMAKE_CXX_COMPILER" in tail):
        raise PrepareError(
            7,
            "no C++ compiler found. Install one (Linux: g++ or clang++; Windows: Visual Studio Build Tools, C++ workload, or LLVM-MinGW with Ninja) "
            "or pass --cxx PATH",
        )
    raise PrepareError(5, f"configuring {what} failed (exit {code}); last lines:\n{tail}")


def cache_value(cache: Path, key: str) -> str | None:
    try:
        for line in cache.read_text(errors="replace").splitlines():
            if line.startswith(key + ":"):
                return line.split("=", 1)[1]
    except OSError:
        pass
    return None


def find_binary(build: Path, subdirs: list[str], name: str) -> Path | None:
    for sub in subdirs:
        for cfg in ("", "Release"):
            p = build / sub / cfg / exe_name(name)
            if p.is_file():
                return p
    return None


# -- the pipeline ---------------------------------------------------------------------------------------------------


class Prepare:
    def __init__(self, args, rep: Reporter, cancel: Cancel):
        self.a, self.rep, self.cancel = args, rep, cancel
        self.data = Path(args.data)
        self.state_path = self.data / "prepare.json"
        self.state = self._load()
        self.dumps_path = Path(args.dumps) if args.dumps else ROOT / "dumps.toml"
        self.config_dir = Path(args.config_dir) if args.config_dir else ROOT / "config"
        self.t0 = 0.0
        self.ident: ti.Identified | None = None

    # state
    def _load(self) -> dict:
        try:
            return json.loads(self.state_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {"protocol": 1, "state": "new", "stages": {}}

    def save(self, state: str | None = None):
        if state:
            self.state["state"] = state
        self.data.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_name("prepare.json.tmp")
        tmp.write_text(json.dumps(self.state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.state_path)

    def rec(self, sid: str) -> dict:
        return self.state["stages"].get(sid, {})

    def done(self, sid: str, input_: str, seconds: float, info: dict | None = None):
        self.state["stages"][sid] = {"status": "done", "input": input_, "seconds": round(seconds, 1), "info": info or {}}
        self.save()

    def fresh(self, sid: str, input_: str, outputs: list[Path]) -> bool:
        r = self.rec(sid)
        return r.get("status") == "done" and r.get("input") == input_ and all(o.exists() for o in outputs)

    # paths
    @property
    def game(self) -> Path: return self.data / "game"
    @property
    def generated(self) -> Path: return self.data / "generated"
    @property
    def build(self) -> Path: return self.data / "build"
    @property
    def bin(self) -> Path: return self.data / "bin"

    def platform(self) -> str:
        return self.state["verify_info"]["platform"] if "verify_info" in self.state else ""

    # ---- stage inputs (also used by --check) ----
    def image_stamp(self) -> list:
        p = Path(self.a.image)
        st = p.stat()
        return [str(p.resolve()), st.st_size, st.st_mtime_ns]

    def verify_input(self) -> str:
        return sha("verify", LAYOUT, file_sha(self.dumps_path), self.image_stamp(), self.a.release)

    def info(self) -> dict:
        return self.state["verify_info"]

    def cfg_path(self) -> Path:
        return self.config_dir / f"{self.info()['release_id']}.toml"

    def extract_input(self) -> str:
        i = self.info()
        return sha("extract", LAYOUT, i["sha1"], i["release_id"], bool(self.a.link), file_sha(self.cfg_path()))

    def toolkit_src(self) -> Path:
        return find_toolkit(self.a.toolkit, self.info()["platform"])

    def tools_id(self, tools: Tools) -> str:
        return sha(tools.cmake, tools.cxx, tools.generator, tools.gen_cmd, os.environ.get("CMAKE_GENERATOR"))

    def generator_input(self, tools: Tools) -> str:
        return sha("generator", fingerprint_tree(self.toolkit_src()), self.tools_id(tools), tools.gen_cmd)

    def generate_input(self, tools: Tools) -> str:
        return sha("generate", self.extract_input(), self.generator_input(tools), file_sha(self.cfg_path()), self.a.opt)

    def compile_input(self, tools: Tools) -> str:
        return sha("compile", self.generate_input(tools), self.a.sdl, self.a.opt)

    # ---- the run ----
    def run(self) -> int:
        a = self.a
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "logs").mkdir(exist_ok=True)
        if a.check:
            return self.check()
        total = len(STAGES)
        base = 0.0
        if warning := long_path_warning(self.data):
            self.rep.line(f"warn {warning}")
        self.state.update({"state": "preparing", "tool": f"toa-prepare {VERSION}"})
        (self.data / "prepared.ok").unlink(missing_ok=True)
        self.save()
        try:
            for n, (sid, title, weight) in enumerate(STAGES, 1):
                self.rep.start(sid, n, total, title, base, weight)
                self.t0 = time.monotonic()
                try:
                    status = getattr(self, "stage_" + sid)()
                except Cancelled:
                    self.rep.end(sid, "cancelled", time.monotonic() - self.t0)
                    raise
                except PrepareError:
                    self.rep.end(sid, "failed", time.monotonic() - self.t0)
                    raise
                self.rep.end(sid, status, time.monotonic() - self.t0)
                base += weight
            self.rep.line("progress 1.000 Done")
            self.save("ready")
            (self.data / "prepared.ok").write_text("ready\n", encoding="utf-8")  # the launcher's `done` file, written last
            self.rep.line(f"result ready 0 the game is prepared in {self.data}")
            return 0
        except Cancelled:
            self.save("cancelled")
            self.rep.line("result cancelled 130 cancelled")
            return 130
        except PrepareError as e:
            self.state["error"] = e.message
            self.save("failed")
            self.rep.line(f"result failed {e.code} {e.message.splitlines()[0]}")
            for extra in e.message.splitlines()[1:]:
                self.rep.note(extra)
            return e.code

    def prog(self, sid: str, text: str) -> ti.Progress:
        return lambda d, t: self.rep.progress(sid, d, t, text)

    # ---- verify ----
    def stage_verify(self) -> str:
        a = self.a
        if not a.image:
            if self.rec("verify").get("status") == "done" and "verify_info" in self.state and a.resume:
                self.announce()
                return "skipped"
            raise PrepareError(2, "no image given and nothing kept to rebuild from: give the game image")
        image = Path(a.image)
        if not image.is_file():
            raise PrepareError(3, f"{image}: no such file")
        inp = self.verify_input()
        if a.resume and self.fresh("verify", inp, []) and "verify_info" in self.state:
            self.announce()
            return "skipped"
        releases = ti.load_dumps(self.dumps_path)
        ident = ti.identify_image(image, releases, self.prog("verify", "Reading the image"), self.cancel)
        if a.release and a.release != ident.release_id:
            raise PrepareError(3, f"{image.name} is {ident.release_id}, not {a.release}")
        self.ident = ident
        self.state["verify_info"] = {
            "release_id": ident.release_id, "platform": ident.platform, "status": ident.release.get("status", "planned"),
            "title": ident.release.get("title", "Tales of the Abyss"), "region": ident.release.get("region", ""),
            "dump": {"name": ident.dump["name"], "kind": ident.dump["kind"], "sha1": ident.sha1, "size": ident.size},
            "sha1": ident.sha1,
        }
        self.announce(first=True)
        self.done("verify", inp, time.monotonic() - self.t0, {k: ident.info.get(k) for k in ("boot", "disc_version", "product_code", "title_id")})
        return "ok"

    def announce(self, first: bool = False):
        i = self.info()
        status = i["status"]
        if status not in TESTED:
            self.rep.line(f"warn {i['release_id']} has not been tested through toa-prepare yet (status {status}); it may not run")
            self.rep.line(f"release {i['release_id']} unsupported {i['title']}")
        else:
            self.rep.line(f"release {i['release_id']} {status} {i['title']}")
        if i["dump"]["kind"] == "undub":
            self.rep.note("the image is the fan-made undub of the USA disc; it is recognised by its hash")

    # ---- extract ----
    def stage_extract(self) -> str:
        i = self.info()
        outputs = [self.game / ("disc.iso" if i["platform"] == "ps2" else "title.cxi")]
        inp = self.extract_input()
        if self.a.resume and self.fresh("extract", inp, outputs):
            return "skipped"
        if not self.a.image:
            if self.fresh("extract", self.rec("extract").get("input", ""), outputs):
                return "skipped"
            raise PrepareError(2, "the kept game files are missing or out of date: give the game image")
        ident = self.identity()
        cfg = tomllib.loads(self.cfg_path().read_text("utf-8"))
        # the copy (PS2 with --link: none) plus the generated code and objects (PS2 about 1.2 GB, 3DS about 0.6 GB) and a margin
        need = (0 if (i["platform"] == "ps2" and self.a.link) else ident.size) + (1200 << 20) + (256 << 20)
        if free_space(self.data) < need:
            raise PrepareError(4, f"not enough free disk space in {self.data}: need about {need >> 20} MB, have {free_space(self.data) >> 20} MB")
        shutil.rmtree(self.game, ignore_errors=True)
        text = "Copying the game files"
        if i["platform"] == "ps2":
            info = ti.extract_ps2(ident, cfg, self.game, bool(self.a.link), self.prog("extract", text), self.cancel)
        else:
            info = ti.extract_3ds(ident, cfg, self.game, self.prog("extract", text), self.cancel)
        self.done("extract", inp, time.monotonic() - self.t0, info)
        return "ok"

    def identity(self) -> ti.Identified:
        """The image of this run as `Identified` (from verify, or rebuilt from the recorded result)."""
        if self.ident:
            return self.ident
        i = self.info()
        releases = ti.load_dumps(self.dumps_path)
        rel = next(r for r in releases if r["id"] == i["release_id"])
        dump = next(d for d in rel["dump"] if d["name"] == i["dump"]["name"])
        path = Path(self.a.image)
        from dump_identify import disc_header, ncsd_header

        facts = (disc_header if i["platform"] == "ps2" else ncsd_header)(path)
        self.ident = ti.Identified(i["platform"], rel, dump, facts, i["sha1"], i["dump"]["size"], path)
        return self.ident

    # ---- generator ----
    def stage_generator(self) -> str:
        i = self.info()
        platform = i["platform"]
        tools = find_tools(self.a, platform)
        src = self.toolkit_src()
        gen_name = "ps2-gen" if platform == "ps2" else "arm11-gen"
        if tools.gen_cmd:
            self.state["generator"] = tools.gen_cmd
            self.done("generator", self.generator_input(tools), 0, {"override": True})
            return "skipped"
        inp = self.generator_input(tools)
        bdir = self.build / "generator"
        exe = find_binary(bdir, [""], gen_name)
        if self.a.resume and self.fresh("generator", inp, [exe] if exe else [self.data / "no-such"]):
            self.state["generator"] = [str(exe)]
            return "skipped"
        flags = cmake_flags(tools) + (["-DBUILD_TESTING=OFF"] if platform == "ps2" else ["-DARM11_BUILD_TESTS=OFF", "-DARM11_SDL=OFF"])
        code, tail = run_cmd(tools.cmake + ["-S", str(src), "-B", str(bdir)] + flags, cwd=None, rep=self.rep, cancel=self.cancel)
        check_configure_failure(code, tail, "the code generator")
        code, tail = run_cmd(
            tools.cmake + ["--build", str(bdir), "--target", gen_name, "--parallel", str(self.jobs())] + tools.build_args(),
            cwd=None, rep=self.rep, cancel=self.cancel, on_line=self.build_progress("generator", "Building the code generator"),
        )
        if code:
            raise PrepareError(5, f"building {gen_name} failed (exit {code}); last lines:\n{tail}")
        exe = find_binary(bdir, [""], gen_name)
        if not exe:
            raise PrepareError(5, f"{gen_name} was not produced in {bdir}")
        self.state["generator"] = [str(exe)]
        self.done("generator", inp, time.monotonic() - self.t0)
        return "ok"

    def jobs(self) -> int:
        return self.a.jobs or default_jobs()

    def build_progress(self, sid: str, text: str):
        rx = re.compile(r"^\[\s*(\d+)/(\d+)\]|^\[\s*(\d+)%\]")

        def cb(line: str):
            m = rx.match(line)
            if not m:
                return
            if m.group(1):
                self.rep.progress(sid, int(m.group(1)), int(m.group(2)), text)
            else:
                self.rep.progress(sid, int(m.group(3)), 100, text)

        return cb

    # ---- generate ----
    def stage_generate(self) -> str:
        i = self.info()
        platform = i["platform"]
        tools = find_tools(self.a, platform)
        inp = self.generate_input(tools)
        marker = self.generated / "CMakeLists.txt" if platform == "3ds" else self.generated / "game_table.cpp"
        if self.a.resume and self.fresh("generate", inp, [marker]):
            return "skipped"
        cfgfile = self.cfg_path()
        cfg = tomllib.loads(cfgfile.read_text("utf-8"))
        gen = self.state.get("generator") or tools.gen_cmd
        if not gen:
            raise PrepareError(7, "the code generator is not built")
        part = self.data / "generated.partial"
        shutil.rmtree(part, ignore_errors=True)
        work = self.build / "work"
        work.mkdir(parents=True, exist_ok=True)
        if platform == "ps2":
            cfg_out = work / "ps2.cfg"
            try:
                cfg_out.write_text(ps2_config.to_cfg(cfg), encoding="utf-8")
            except ValueError as e:
                raise PrepareError(7, f"config/{i['release_id']}.toml: {e}") from e
            cmd = gen + ["-", str(part), "--iso", str(self.game / "disc.iso"), "--config", str(cfg_out), "--stats"]
        else:
            cmd = gen + [str(self.game / "title.cxi"), str(part)]
        code, tail = run_cmd(cmd, cwd=None, rep=self.rep, cancel=self.cancel)
        if code:
            raise PrepareError(6, f"the code generator failed (exit {code}); last lines:\n{tail}")
        if platform == "3ds":
            self.check_code_hash(part, cfg)
        shutil.rmtree(self.generated, ignore_errors=True)
        os.replace(part, self.generated)
        self.done("generate", inp, time.monotonic() - self.t0, {"files": sum(1 for _ in self.generated.glob("*.cpp"))})
        return "ok"

    def check_code_hash(self, out: Path, cfg: dict):
        want = cfg.get("executable", {}).get("code_sha256")
        if not want:
            return
        text = (out / "arm11_program.cpp").read_text("utf-8", "replace") if (out / "arm11_program.cpp").exists() else ""
        # the program file holds the SHA-256 as a byte array: `{0x3a, 0x18, ...}` (32 entries)
        have = ["".join(f"{int(b, 16):02x}" for b in m.split(",")) for m in re.findall(r"\{((?:\s*0x[0-9a-fA-F]{2},?){32})\s*\}", text)]
        if want not in have:
            raise PrepareError(6, f"the generated program is not the one expected for {self.info()['release_id']} (decompressed .code SHA-256 {want} not in arm11_program.cpp)")

    # ---- compile ----
    def stage_compile(self) -> str:
        i = self.info()
        platform = i["platform"]
        tools = find_tools(self.a, platform)
        inp = self.compile_input(tools)
        runner, sub = RUNNERS[platform]
        out = self.bin / exe_name(runner)
        if self.a.resume and self.fresh("compile", inp, [out]):
            return "skipped"
        src = self.toolkit_src()
        bdir = self.build / "game"
        sdl = self.a.sdl
        if platform == "ps2":
            proj = self.build / "proj"
            proj.mkdir(parents=True, exist_ok=True)
            (proj / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.20)\nproject(toa_ps2 CXX)\nset(CMAKE_CXX_STANDARD 17)\nset(CMAKE_CXX_STANDARD_REQUIRED ON)\n"
                "if(NOT CMAKE_BUILD_TYPE)\n  set(CMAKE_BUILD_TYPE Release)\nendif()\n"
                "if(WIN32 AND NOT MSVC)\n  add_link_options(-static)  # MinGW toolchains: no runtime DLLs next to game_run.exe\nendif()\n"
                f'add_subdirectory("{src.as_posix()}" ps2 EXCLUDE_FROM_ALL)\nadd_subdirectory("{self.generated.as_posix()}" gen)\n',
                encoding="utf-8",
            )
            flags = ["-DBUILD_TESTING=OFF"] + {"system": [], "fetch": ["-DPS2RT_FETCH_SDL=ON"], "off": ["-DPS2RT_WITH_SDL=OFF"]}[sdl]
            source = proj
            target, subdirs = "game_run", ["gen"]
        else:
            flags = [f"-DARM11_ROOT={src.as_posix()}", f"-DARM11_GEN_OPT={self.a.opt}"] + {"system": [], "fetch": ["-DARM11_FETCH_SDL=ON"], "off": ["-DARM11_SDL=OFF"]}[sdl]
            source = self.generated
            target, subdirs = "3ds-run", [""]
        code, tail = run_cmd(tools.cmake + ["-S", str(source), "-B", str(bdir)] + cmake_flags(tools) + flags, cwd=None, rep=self.rep, cancel=self.cancel)
        check_configure_failure(code, tail, "the game")
        if sdl == "system":
            key, lib = ("SDL2_DIR", "SDL2") if platform == "ps2" else ("SDL3_DIR", "SDL3")
            v = cache_value(bdir / "CMakeCache.txt", key)
            if v is None or v.endswith("NOTFOUND"):
                hint = (
                    "install the SDL2 development files (Linux: libsdl2-dev), or pass --sdl fetch to download and build SDL2 once, "
                    "or --sdl off for a runner without a window (tests only)" if platform == "ps2"
                    else "install the SDL3 development files (the window, audio and the OpenGL renderer need them), or pass --sdl fetch to download and build SDL3 once, "
                    "or --sdl off for a runner without a window (tests only)"
                )
                raise PrepareError(7, f"{lib} was not found, so the game would have no window. {hint}")
        code, tail = run_cmd(
            tools.cmake + ["--build", str(bdir), "--target", target, "--parallel", str(self.jobs())] + tools.build_args(),
            cwd=None, rep=self.rep, cancel=self.cancel, on_line=self.build_progress("compile", "Compiling the game"),
        )
        if code:
            raise PrepareError(5, f"compiling the game failed (exit {code}); last lines:\n{tail}")
        exe = find_binary(bdir, subdirs, runner)
        if not exe:
            raise PrepareError(5, f"{runner} was not produced in {bdir}")
        self.bin.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        shutil.copy2(exe, tmp)
        os.replace(tmp, out)
        self.done("compile", inp, time.monotonic() - self.t0, {"sdl": sdl, "bytes": out.stat().st_size})
        return "ok"

    # ---- finalize ----
    def stage_finalize(self) -> str:
        i = self.info()
        (self.data / "saves").mkdir(exist_ok=True)
        platform = i["platform"]
        window = self.a.sdl != "off"
        if platform == "ps2":
            cfg = tomllib.loads(self.cfg_path().read_text("utf-8"))
            exe = cfg["executable"]["path"]
            run = {"program": f"bin/{exe_name('game_run')}", "args": [f"game/{exe}", "--iso", "game/disc.iso", "--memcard", "saves/card0.ps2"] + (["--gs", "auto"] if window else ["--headless"])}
        else:
            run = {"program": f"bin/{exe_name('3ds-run')}", "args": ["game/title.cxi", "--lenient", "--save-dir", "saves"] + (["--window", "2"] if window else [])}
        self.state.update({
            "release_id": i["release_id"], "platform": platform, "release": i["title"], "status": i["status"],
            "run": run, "sdl": self.a.sdl,
            "versions": {"toa_prepare": VERSION, "toolkit": fingerprint_tree(self.toolkit_src()), "dumps": file_sha(self.dumps_path)},
            "paths": {"game": "game", "bin": "bin", "saves": "saves", "generated": "generated", "build": "build"},
        })
        self.save()
        if self.a.clean:
            shutil.rmtree(self.generated, ignore_errors=True)
            shutil.rmtree(self.build, ignore_errors=True)
            for s in ("generator", "generate", "compile"):
                self.state["stages"].pop(s, None)
        return "ok"

    # ---- --check ----
    def check(self) -> int:
        stale = 0
        if "verify_info" not in self.state:
            self.rep.line("check verify stale")
            return 10
        tools = find_tools(self.a, self.info()["platform"])
        steps = [
            ("verify", self.rec("verify").get("input"), []),
            ("extract", self.extract_input(), []),
            ("generator", self.generator_input(tools), []),
            ("generate", self.generate_input(tools), []),
            ("compile", self.compile_input(tools), [self.bin / exe_name(RUNNERS[self.info()["platform"]][0])]),
        ]
        for sid, inp, outs in steps:
            r = self.rec(sid)
            ok = r.get("status") == "done" and (sid == "verify" or r.get("input") == inp) and all(o.exists() for o in outs)
            stale += not ok
            self.rep.line(f"check {sid} {'up-to-date' if ok else 'stale'}")
        return 10 if stale else 0


def lock_data(data: Path):
    data.mkdir(parents=True, exist_ok=True)
    f = open(data / ".prepare.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise PrepareError(9, f"another toa-prepare is working on {data}")
    return f


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="toa-prepare", description="Build Tales of the Abyss from your own game image (docs/PREPARE.md).")
    p.add_argument("image", nargs="?", help="PS2 .iso or decrypted 3DS .3ds/.cci (omit with --resume to rebuild from the kept files)")
    p.add_argument("--data", required=True, help="the instance folder everything is written to")
    p.add_argument("--release", choices=["ps2-us", "ps2-jp", "3ds-us", "3ds-jp", "3ds-eu"], help="check that the image is this release")
    p.add_argument("--jobs", type=int, default=0, help="compiler processes (default: min(cores, memory / 1.5 GB))")
    p.add_argument("--resume", action="store_true", help="skip every stage whose input is unchanged and whose output is there")
    p.add_argument("--check", action="store_true", help="exit 0 if the instance is up to date, 10 if not; builds nothing")
    p.add_argument("--link", action="store_true", help="PS2: link the image into the instance (hard or symbolic link) instead of copying 4 GB")
    p.add_argument("--clean", action="store_true", help="delete the generated code and build folders when done (they are rebuilt from game/)")
    p.add_argument("--sdl", choices=["system", "fetch", "off"], default="system", help="window and sound: the system's SDL (default), download and build SDL once (SDL2 for the PS2 runner, SDL3 for the 3DS runner), or none")
    p.add_argument("--opt", default="-O1", help="3DS generated code optimisation level (-O0 builds fastest)")
    p.add_argument("--cancel-file", help="stop cleanly when this file appears (it must not exist at start)")
    p.add_argument("--toolkit", help="folder with ps2recomp/ and arm11/ sources (release: toolkit/; see tools/make_toolkit.py)")
    p.add_argument("--cmake", help="the cmake command (default: the one on PATH)")
    p.add_argument("--cxx", help="the C++ compiler for CMake (default: its own choice, or $CXX)")
    p.add_argument("--ps2-gen", help="development: use this ps2-gen command instead of building one")
    p.add_argument("--arm11-gen", help="development: use this arm11-gen command instead of building one")
    p.add_argument("--dumps", help="development: another dumps.toml")
    p.add_argument("--config-dir", help="development: another config folder")
    return p


def main(argv: list[str]) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", newline="\n")
        except (AttributeError, ValueError):
            pass
    args = parser().parse_args(argv)
    cancel_file = Path(args.cancel_file) if args.cancel_file else None
    if cancel_file and cancel_file.exists():
        print("toa-prepare: the cancel file exists already", file=sys.stderr)
        return 2
    data = Path(args.data)
    try:
        lockf = lock_data(data)
    except PrepareError as e:
        print(f"result failed {e.code} {e.message}")
        return e.code
    (data / "logs").mkdir(exist_ok=True)
    log = data / "logs" / "prepare.log"
    if log.exists() and log.stat().st_size > (4 << 20):
        os.replace(log, log.with_name("prepare.log.1"))
    rep = Reporter(None if args.check else log)
    rep.line(f"protocol 1 toa-prepare {VERSION}")
    try:
        return Prepare(args, rep, Cancel(cancel_file)).run()
    except Cancelled:
        rep.line("result cancelled 130 cancelled")
        return 130
    except PrepareError as e:
        rep.line(f"result failed {e.code} {e.message.splitlines()[0]}")
        return e.code
    except Exception as e:  # noqa: BLE001
        rep.line(f"result failed 1 unexpected error: {type(e).__name__}: {e}")
        return 1
    finally:
        lockf.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
