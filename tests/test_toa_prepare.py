"""toa-prepare end to end on synthetic images, with stand-ins for cmake and the code generators (tests/fakes)."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import toa_image as ti  # noqa: E402
import toa_prepare as tp  # noqa: E402
from test_dump_identify import build_iso, build_ncsd  # noqa: E402
from test_toa_image import PS2_FILES  # noqa: E402

FAKES = ROOT / "tests" / "fakes"
EXE = ".exe" if os.name == "nt" else ""


def q(p) -> str:
    return '"' + str(p) + '"'


class Env:
    """One test's world: a dumps.toml that lists the synthetic images, a toolkit folder, the log of the fake tools."""

    def __init__(self, tmp: Path, monkeypatch):
        self.tmp = tmp
        self.mp = monkeypatch
        self.log = tmp / "calls.log"
        self.log.write_text("")
        monkeypatch.setenv("FAKE_LOG", str(self.log))
        self.toolkit = tmp / "toolkit"
        for sub in ("ps2recomp", "arm11"):
            (self.toolkit / sub).mkdir(parents=True)
            (self.toolkit / sub / "CMakeLists.txt").write_text("# stand-in\n")
        self.data = tmp / "data"
        self.dumps = tmp / "dumps.toml"
        self.entries: list[str] = []

    def add_dump(self, rid: str, platform: str, image: Path, kind="retail", status="alpha", name=None):
        sha1 = hashlib.sha1(image.read_bytes()).hexdigest()
        self.entries.append(
            f'[[release]]\nid = "{rid}"\nplatform = "{platform}"\ntitle = "Tales of the Abyss"\nstatus = "{status}"\n'
            f'[[release.dump]]\nname = "{name or image.name}"\nkind = "{kind}"\nsha1 = "{sha1}"\n'
        )
        self.dumps.write_text("format = 1\n" + "\n".join(self.entries))

    def ps2_image(self, rid="ps2-us", **kw) -> Path:
        p = self.tmp / "game.iso"
        build_iso(p, PS2_FILES, raw=False)
        self.add_dump(rid, "playstation-2", p, **kw)
        return p

    def ds_image(self, flags7=0x04, rid="3ds-us", **kw) -> Path:
        p = self.tmp / "game.3ds"
        build_ncsd(p, flags7)
        self.add_dump(rid, "nintendo-3ds", p, **kw)
        return p

    def argv(self, *extra, image: Path | None = None, sdl="off") -> list[str]:
        a = [str(image)] if image else []
        a += ["--data", str(self.data), "--dumps", str(self.dumps), "--toolkit", str(self.toolkit), "--jobs", "2",
              "--cmake", f"{q(sys.executable)} {q(FAKES / 'fake_cmake.py')}",
              "--ps2-gen", f"{q(sys.executable)} {q(FAKES / 'fake_gen.py')}",
              "--arm11-gen", f"{q(sys.executable)} {q(FAKES / 'fake_gen.py')}", "--sdl", sdl]
        return a + list(extra)

    def calls(self) -> list[list[str]]:
        return [json.loads(l) for l in self.log.read_text().splitlines() if l]

    def state(self) -> dict:
        return json.loads((self.data / "prepare.json").read_text())


@pytest.fixture
def env(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("CMAKE_GENERATOR", raising=False)
    monkeypatch.delenv("CXX", raising=False)
    e = Env(tmp_path, monkeypatch)
    e.out = lambda: capsys.readouterr().out
    return e


def stage_ends(out: str) -> dict:
    return {l.split()[1]: l.split()[2] for l in out.splitlines() if l.startswith("stage-end")}


def test_ps2_prepare_from_image_to_runner(env):
    img = env.ps2_image()
    assert tp.main(env.argv(image=img)) == 0
    out = env.out()
    lines = out.splitlines()
    assert lines[0].startswith("protocol 1 toa-prepare")
    assert "release ps2-us alpha Tales of the Abyss" in lines and lines[-1].startswith("result ready 0")
    assert stage_ends(out) == dict(verify="ok", extract="ok", generator="skipped", generate="ok", compile="ok", finalize="ok")
    assert any(l.startswith("progress ") for l in lines) and "progress 1.000 Done" in lines
    d = env.data
    assert (d / "game" / "disc.iso").read_bytes() == img.read_bytes()
    assert (d / "game" / "SLUS_213.86").read_bytes() == PS2_FILES["SLUS_213.86"]
    assert (d / "bin" / ("game_run" + EXE)).is_file() and (d / "prepared.ok").exists()
    st = env.state()
    assert st["state"] == "ready" and st["release_id"] == "ps2-us" and st["platform"] == "ps2"
    assert st["run"] == {"program": "bin/game_run" + EXE, "args": ["game/SLUS_213.86", "--iso", "game/disc.iso", "--memcard", "saves/card0.ps2", "--headless"]}
    # the generator got the release's executable and overlays, and the disc kept in the instance
    cfg = (d / "generated" / "config.seen").read_text()
    assert "exe SLUS_213.86" in cfg and "overlay btl TO7ROOT.CVM|/OV_PDVD_BTL_US.OVL" in cfg
    assert (d / "generated" / "iso.seen").read_text() == str(d / "game" / "disc.iso")
    # the runtime project builds the generated code and the runner target, with the window switched off
    configure = [c for c in env.calls() if "-S" in c and "game" in c[c.index("-B") + 1].split(os.sep)[-1:]]
    assert configure and "-DPS2RT_WITH_SDL=OFF" in configure[0] and "-DBUILD_TESTING=OFF" in configure[0]
    proj = (d / "build" / "proj" / "CMakeLists.txt").read_text()
    assert (d / "generated").as_posix() in proj and "toolkit/ps2recomp" in proj


def test_3ds_prepare_extracts_partition_and_checks_the_code_hash(env):
    img = env.ds_image()
    cfgdir = env.tmp / "config"
    cfgdir.mkdir()
    (cfgdir / "3ds-us.toml").write_text('release = "3ds-us"\nproduct_code = "CTR-P-AABE"\n[executable]\ncode_sha256 = "%s"\n' % ("ab" * 32))
    env.mp.setenv("FAKE_CODE_SHA", "ab" * 32)
    assert tp.main(env.argv("--config-dir", str(cfgdir), image=img)) == 0
    d = env.data
    assert (d / "game" / "title.cxi").read_bytes() == img.read_bytes()[0x4000:0x4000 + 0x2000]
    assert (d / "generated" / "image.seen").read_text() == b"NCCH".hex()  # the generator was given the extracted partition
    assert (d / "bin" / ("3ds-run" + EXE)).is_file()
    run = env.state()["run"]
    assert run["args"] == ["game/title.cxi", "--lenient", "--save-dir", "saves"]  # --sdl off: no window
    arm_cfg = [c for c in env.calls() if "-DARM11_GEN_OPT=-O1" in c]
    assert arm_cfg and "-DARM11_SDL=OFF" in arm_cfg[0] and any(a.startswith("-DARM11_ROOT=") for a in arm_cfg[0])


def test_3ds_code_hash_mismatch_fails_the_generate_stage(env):
    img = env.ds_image()
    cfgdir = env.tmp / "config"
    cfgdir.mkdir()
    (cfgdir / "3ds-us.toml").write_text('release = "3ds-us"\nproduct_code = "CTR-P-AABE"\n[executable]\ncode_sha256 = "%s"\n' % ("ab" * 32))
    env.mp.setenv("FAKE_CODE_SHA", "cd" * 32)
    assert tp.main(env.argv("--config-dir", str(cfgdir), image=img)) == 6
    out = env.out()
    assert "stage-end generate failed" in out and "result failed 6" in out
    assert env.state()["state"] == "failed" and not (env.data / "prepared.ok").exists()


def test_3ds_fetch_sdl_asks_the_runtime_project_to_download_sdl3(env):
    img = env.ds_image()
    cfgdir = env.tmp / "config"
    cfgdir.mkdir()
    (cfgdir / "3ds-us.toml").write_text('release = "3ds-us"\nproduct_code = "CTR-P-AABE"\n[executable]\ncode_sha256 = "%s"\n' % ("ab" * 32))
    env.mp.setenv("FAKE_CODE_SHA", "ab" * 32)
    assert tp.main(env.argv("--config-dir", str(cfgdir), image=img, sdl="fetch")) == 0
    arm_cfg = [c for c in env.calls() if "-DARM11_GEN_OPT=-O1" in c]
    assert arm_cfg and "-DARM11_FETCH_SDL=ON" in arm_cfg[0] and "-DARM11_SDL=OFF" not in arm_cfg[0]


def test_encrypted_3ds_image_is_refused_with_the_collection_message(env):
    img = env.ds_image(flags7=0x00)
    assert tp.main(env.argv(image=img)) == 3
    out = env.out()
    assert "result failed 3" in out and "decryption code" in out and "stage-end verify failed" in out
    assert not env.calls()  # nothing was built, nothing extracted
    assert not (env.data / "game").exists()


def test_unknown_image_and_release_mismatch_are_refused(env):
    img = env.ps2_image()
    assert tp.main(env.argv("--release", "ps2-jp", image=img)) == 3
    assert "is ps2-us, not ps2-jp" in env.out()
    other = env.tmp / "other.iso"
    build_iso(other, {**PS2_FILES, "TO7ROOT.CVM": b"different"}, raw=False)
    assert tp.main(env.argv(image=other)) == 3
    assert "not a known dump" in env.out()


def test_untested_release_warns_and_is_announced_unsupported(env):
    img = env.ps2_image(status="analysis")
    assert tp.main(env.argv(image=img)) == 0
    lines = env.out().splitlines()
    assert any(l.startswith("warn ps2-us has not been tested") for l in lines)
    assert "release ps2-us unsupported Tales of the Abyss" in lines


def test_resume_skips_what_is_done_and_rebuilds_without_the_image(env):
    img = env.ps2_image()
    assert tp.main(env.argv(image=img)) == 0
    env.out()
    n = len(env.calls())
    assert tp.main(env.argv("--resume", image=img)) == 0
    ends = stage_ends(env.out())
    assert ends == dict(verify="skipped", extract="skipped", generator="skipped", generate="skipped", compile="skipped", finalize="ok")
    assert len(env.calls()) == n  # no tool ran
    # the launcher's rebuild after an update: no image at all, the kept files are enough
    img.unlink()
    (env.data / "bin" / ("game_run" + EXE)).unlink()
    assert tp.main(env.argv("--resume")) == 0
    ends = stage_ends(env.out())
    assert ends["verify"] == "skipped" and ends["extract"] == "skipped" and ends["compile"] == "ok"
    assert (env.data / "bin" / ("game_run" + EXE)).is_file()


def test_without_resume_everything_runs_again(env):
    img = env.ps2_image()
    assert tp.main(env.argv(image=img)) == 0
    env.out()
    assert tp.main(env.argv(image=img)) == 0
    assert stage_ends(env.out())["compile"] == "ok"


def test_rebuild_without_image_needs_the_kept_files(env):
    assert tp.main(env.argv("--resume")) == 2
    assert "result failed 2" in env.out()
    img = env.ps2_image()
    assert tp.main(env.argv(image=img)) == 0
    env.out()
    img.unlink()
    (env.data / "game" / "disc.iso").unlink()
    assert tp.main(env.argv("--resume")) == 2


def test_changed_toolkit_makes_the_build_stale_and_it_is_rebuilt(env):
    img = env.ps2_image()
    assert tp.main(env.argv(image=img)) == 0
    env.out()
    assert tp.main(env.argv("--check")) == 0
    assert "check compile up-to-date" in env.out()
    (env.toolkit / "ps2recomp" / "CMakeLists.txt").write_text("# a new version of the runtime\n")
    assert tp.main(env.argv("--check")) == 10
    out = env.out()
    assert "check verify up-to-date" in out and "check extract up-to-date" in out and "check compile stale" in out
    assert tp.main(env.argv("--resume")) == 0
    ends = stage_ends(env.out())
    assert ends["verify"] == "skipped" and ends["extract"] == "skipped" and ends["compile"] == "ok"
    assert tp.main(env.argv("--check")) == 0


def test_missing_sdl_is_an_error_with_the_way_out(env):
    img = env.ps2_image()
    env.mp.setenv("FAKE_NO_SDL", "1")
    assert tp.main(env.argv(image=img, sdl="system")) == 7
    out = env.out()
    assert "SDL2 was not found" in out and "libsdl2-dev" not in out.splitlines()[-1] or "--sdl" in out
    assert tp.main(env.argv(image=img, sdl="off")) == 0


def test_window_runner_has_no_headless_flag(env):
    img = env.ps2_image()
    assert tp.main(env.argv(image=img, sdl="system")) == 0
    assert "--headless" not in env.state()["run"]["args"]
    assert env.state()["run"]["args"][-2:] == ["--gs", "auto"]  # the host GPU backend in the window, the software GS when no context can be made
    flags = [c for c in env.calls() if "-S" in c and "-DBUILD_TESTING=OFF" in c and any("proj" in a for a in c)]
    assert flags and "-DPS2RT_WITH_SDL=OFF" not in flags[0] and "-DPS2RT_FETCH_SDL=ON" not in flags[0]
    assert tp.main(env.argv(image=img, sdl="fetch")) == 0
    assert any("-DPS2RT_FETCH_SDL=ON" in c for c in env.calls())


def test_missing_compiler_and_failing_build_are_reported(env):
    img = env.ps2_image()
    env.mp.setenv("FAKE_NO_COMPILER", "1")
    assert tp.main(env.argv(image=img)) == 7
    assert "no C++ compiler found" in env.out()
    env.mp.delenv("FAKE_NO_COMPILER")
    env.mp.setenv("FAKE_FAIL_BUILD", "1")
    assert tp.main(env.argv(image=img)) == 5
    out = env.out()
    assert "result failed 5" in out and "stage-end compile failed" in out
    assert "something went wrong in a.cpp" in (env.data / "logs" / "prepare.log").read_text()
    # the failed build left the finished stages in place: the next run resumes at the compile
    env.mp.delenv("FAKE_FAIL_BUILD")
    assert tp.main(env.argv("--resume", image=img)) == 0
    ends = stage_ends(env.out())
    assert ends["extract"] == "skipped" and ends["generate"] == "skipped" and ends["compile"] == "ok"


def test_cmake_missing_is_exit_7(env, monkeypatch):
    img = env.ps2_image()
    monkeypatch.setenv("PATH", str(env.tmp))
    argv = [a for a in env.argv(image=img)]
    i = argv.index("--cmake")
    del argv[i:i + 2]
    assert tp.main(argv) == 7
    assert "CMake" in env.out()


def test_cancel_while_building_stops_the_child_and_marks_the_state(env):
    img = env.ps2_image()
    cancel = env.tmp / "cancel"
    env.mp.setenv("FAKE_CANCEL_FILE", str(cancel))
    assert tp.main(env.argv("--cancel-file", str(cancel), image=img)) == 130
    out = env.out()
    assert "stage-end compile cancelled" in out and "result cancelled 130" in out
    assert env.state()["state"] == "cancelled" and not (env.data / "prepared.ok").exists()


def test_cancel_file_that_exists_at_start_is_a_usage_error(env):
    img = env.ps2_image()
    cancel = env.tmp / "cancel"
    cancel.write_text("")
    assert tp.main(env.argv("--cancel-file", str(cancel), image=img)) == 2


def test_two_runs_on_one_data_folder_are_refused(env):
    img = env.ps2_image()
    lock = tp.lock_data(env.data)
    try:
        assert tp.main(env.argv(image=img)) == 9
    finally:
        lock.close()
    assert tp.main(env.argv(image=img)) == 0


def test_not_enough_space_is_exit_4_before_anything_is_copied(env, monkeypatch):
    img = env.ps2_image()
    monkeypatch.setattr(tp, "free_space", lambda p: 1 << 20)
    assert tp.main(env.argv(image=img)) == 4
    assert "not enough free disk space" in env.out()
    assert not (env.data / "game" / "disc.iso").exists()


def test_link_mode_links_the_disc(env):
    img = env.ps2_image()
    assert tp.main(env.argv("--link", image=img)) == 0
    assert os.path.samefile(env.data / "game" / "disc.iso", img)


def test_clean_removes_the_caches_but_keeps_the_game_and_the_runner(env):
    img = env.ps2_image()
    assert tp.main(env.argv("--clean", image=img)) == 0
    assert not (env.data / "generated").exists() and not (env.data / "build").exists()
    assert (env.data / "game" / "disc.iso").is_file() and (env.data / "bin" / ("game_run" + EXE)).is_file()
    # a later rebuild regenerates from the kept disc
    env.out()
    assert tp.main(env.argv("--resume")) == 0
    ends = stage_ends(env.out())
    assert ends["extract"] == "skipped" and ends["generate"] == "ok"


def test_default_jobs_follow_memory_and_cores(monkeypatch):
    monkeypatch.setattr(tp, "available_memory", lambda: 3000 << 20)
    assert tp.default_jobs() == min(os.cpu_count() or 1, 2)
    monkeypatch.setattr(tp, "available_memory", lambda: 1 << 20)
    assert tp.default_jobs() == 1


def test_split_cmd_keeps_quoted_paths_together():
    assert tp.split_cmd('"/opt/a b/cmake" -x') == ["/opt/a b/cmake", "-x"] or os.name == "nt"
    if os.name == "nt":
        assert tp.split_cmd('"C:\\Program Files\\CMake\\bin\\cmake.exe" -x') == ["C:\\Program Files\\CMake\\bin\\cmake.exe", "-x"]


# -- the launcher side -----------------------------------------------------------------------------------------------


def load_script(name: str):
    path = ROOT / "packaging" / name
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("name", ["recomplauncher.json", "recomplauncher.windows.json"])
def test_launcher_manifest_is_usable(name):
    m = json.loads((ROOT / "packaging" / name).read_text())
    assert m["start"]["program"] and m["prepare"]["program"] and m["repo"] == "To-Recomp/toa-recomp"
    ids = [i["id"] for i in m["inputs"]]
    assert ids == ["image"] and m["inputs"][0]["role"] == "disc"
    assert "{input:image}" in m["prepare"]["args"] and "{data}" in m["prepare"]["args"] and "--resume" in m["prepare"]["args"]
    assert m["prepare"]["keeps_copy"] is True and m["prepare"]["done"] == ["{data}/prepared.ok"]
    exts = m["inputs"][0]["formats"][0]["extensions"]
    assert set(exts) == {"iso", "3ds", "cci"}
    # the arguments the manifest passes are accepted by the program's own parser
    args = tp.parser().parse_args(["/x/img.iso", "--data", "/d", "--resume"])
    assert args.image == "/x/img.iso" and args.resume
    tp.parser().parse_args(["--data", "/d", "--resume"])  # the launcher's rebuild leaves the image out
    win = name.endswith("windows.json")
    assert m["start"]["program"][0].endswith(".cmd") == win and m["prepare"]["program"][0].endswith(".cmd") == win
    for prog in (m["start"]["program"][0], m["prepare"]["program"][0]):
        assert (ROOT / "packaging" / prog).is_file()


def test_manifest_variants_differ_only_in_program_names():
    a = json.loads((ROOT / "packaging" / "recomplauncher.json").read_text())
    b = json.loads((ROOT / "packaging" / "recomplauncher.windows.json").read_text())
    for m, suffix in ((a, ""), (b, ".cmd")):
        m["start"]["program"] = [p.removesuffix(".cmd") for p in m["start"]["program"]]
        m["prepare"]["program"] = [p.removesuffix(".cmd") for p in m["prepare"]["program"]]
    assert a == b


def test_toa_start_builds_the_command_from_prepare_json(tmp_path):
    start = load_script("toa-start")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "game_run").write_text("")
    (tmp_path / "prepare.json").write_text(json.dumps({"state": "ready", "run": {"program": "bin/game_run", "args": ["game/E", "--iso", "game/disc.iso"]}}))
    assert start.command(tmp_path, ["--scale", "2"]) == [str(tmp_path / "bin" / "game_run"), "game/E", "--iso", "game/disc.iso", "--scale", "2"]
    (tmp_path / "prepare.json").write_text(json.dumps({"state": "failed", "run": {}}))
    with pytest.raises(SystemExit, match="not prepared"):
        start.command(tmp_path, [])
    (tmp_path / "prepare.json").write_text(json.dumps({"state": "ready", "run": {"program": "bin/gone", "args": []}}))
    with pytest.raises(SystemExit, match="missing"):
        start.command(tmp_path, [])


def test_every_release_has_a_config_and_the_parser_accepts_them():
    dumps = tomllib.loads((ROOT / "dumps.toml").read_text())["release"]
    choices = set(next(a for a in tp.parser()._actions if a.dest == "release").choices)
    assert {r["id"] for r in dumps} == choices
    for r in dumps:
        cfg = tomllib.loads((ROOT / "config" / f"{r['id']}.toml").read_text())
        assert cfg["release"] == r["id"]
        if r["id"].startswith("3ds"):
            assert cfg["product_code"] == r["serial"] and len(cfg["executable"]["code_sha256"]) == 64
        else:
            assert cfg["serial"] == r["serial"] and cfg["executable"]["path"]


def test_make_toolkit_copies_tracked_files_only(tmp_path):
    def repo(p: Path, files: dict):
        p.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(p)], check=True)
        for n, c in files.items():
            (p / n).parent.mkdir(parents=True, exist_ok=True)
            (p / n).write_text(c)
        subprocess.run(["git", "-C", str(p), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(p), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], check=True)

    repo(tmp_path / "ps2", {"CMakeLists.txt": "a", "src/a.cpp": "b"})
    repo(tmp_path / "tools", {"arm11/CMakeLists.txt": "c", "arm11/src/x.cpp": "d", "other/z": "e"})
    (tmp_path / "ps2" / "untracked.bin").write_text("local")
    import make_toolkit

    assert make_toolkit.main(["--ps2recomp", str(tmp_path / "ps2"), "--tools", str(tmp_path / "tools"), "--out", str(tmp_path / "tk")]) == 0
    tk = tmp_path / "tk"
    assert (tk / "ps2recomp" / "src" / "a.cpp").read_text() == "b" and (tk / "arm11" / "src" / "x.cpp").read_text() == "d"
    assert not (tk / "ps2recomp" / "untracked.bin").exists() and not (tk / "arm11" / "other").exists()
    meta = json.loads((tk / "toolkit.json").read_text())
    assert len(meta["ps2recomp"]["commit"]) == 40 and meta["tools"]["dirty"] is False
    with pytest.raises(SystemExit):
        make_toolkit.main(["--ps2recomp", str(tmp_path / "ps2"), "--tools", str(tmp_path / "tools"), "--out", str(tk)])
    # find_toolkit accepts the result and the fingerprint follows toolkit.json
    assert tp.find_toolkit(str(tk), "ps2") == tk / "ps2recomp" and tp.find_toolkit(str(tk), "3ds") == tk / "arm11"
    assert tp.fingerprint_tree(tk / "arm11") == tp.file_sha(tk / "toolkit.json")


def test_long_data_folder_warning_only_on_windows(tmp_path):
    deep = tmp_path / ("d" * 140)
    assert tp.long_path_warning(deep, windows=False) is None
    assert tp.long_path_warning(tmp_path, windows=True) is None or len(str(tmp_path)) > tp.WINDOWS_PATH_BUDGET
    msg = tp.long_path_warning(deep, windows=True)
    assert msg and "260" in msg and "--data" in msg
