"""tools/arm11_soak.py: the flow a run plays, what counts as a hang, crash and desync, the picture of a desync, and the table."""
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import arm11_soak as t  # noqa: E402

LIVE = [(float(i), 1.0, 50.0) for i in range(20)]
STILL = [(float(i), 1.0, 0.0) for i in range(20)]
TIMEOUT = "3ds-run: control: waitmem TIMEOUT after 9000 frames (frame 9000): waitmem *0x4f5578+0x3dc 0x3f 9000f (the word is 0x00000062)\n"


def test_the_quit_of_a_waitmem_is_taken_off_so_the_run_can_be_photographed_and_the_flow_ends_in_quit():
    text = t.flow_text(["to-engeve"], jp=False)
    lines = text.splitlines()
    assert not any(l.startswith("waitmem") and l.endswith(" quit") for l in lines)
    assert "waitmem *0x4f5578+0x3dc 0x62 10278f" in lines
    assert lines[-1] == "quit" and lines.count("quit") == 1


def test_a_chain_is_its_parts_one_after_the_other_and_jp_uses_the_jp_words():
    us = t.flow_text(["load-hall", "load-slot2"], jp=False).splitlines()
    jp = t.flow_text(["load-hall", "load-slot2"], jp=True).splitlines()
    assert us.index("waitmem *0x4f5578+0x3dc 0x62 9000f") < us.index("waitmem *0x4f5578+0x3dc 0x3f 9000f")
    assert "waitmem *0x4f0500+0x3dc 0x3f 9000f" in jp and not any("0x4f5578" in l for l in jp)


def test_every_flow_has_its_script_and_parts():
    for name, (script, parts, card, _) in t.FLOWS.items():
        assert (t.INPUT / f"{script}.txt").is_file(), name
        for jp in (False, True):
            assert t.flow_text(parts, jp), name
        assert card in ("hall", "slot2")


def test_timed_out_waits_are_found_with_their_line():
    assert t.desyncs("noise\n" + TIMEOUT) == [(9000, 9000, "waitmem *0x4f5578+0x3dc 0x3f 9000f")]
    assert t.desyncs("3ds-run: control: waitmem *0x4f5578+0x3dc 0x62 9000f reached after 6645 frames (frame 6645)\n") == []


def test_a_timed_out_wait_is_a_hang_only_if_the_pictures_had_stopped():
    assert t.classify(0, STILL, TIMEOUT)[0] == "HANG"
    verdict, note = t.classify(0, LIVE, TIMEOUT)
    assert verdict == "DESYNC" and "0x3f" in note
    assert t.classify(0, STILL[:5], TIMEOUT)[0] == "DESYNC"  # a run that stood still for 5 s is not hung


def test_exit_statuses():
    assert t.classify(0, LIVE, "")[0] == "OK"
    assert t.classify(124, LIVE, "")[0] == "OK"
    assert t.classify(-11, LIVE, "")[0] == "CRASH"
    verdict, note = t.classify(70, LIVE, "3ds-run: guest fault at pc 0x00100000\n")
    assert verdict == "CRASH" and "0x00100000" in note
    assert t.classify(71, LIVE, "")[0] == "CRASH"


def test_the_inn_save_that_was_not_written_is_a_desync_of_the_flow_that_should_have_written_it():
    assert t.classify(0, LIVE, "", wrote_slot2=False, wants_slot2=True)[0] == "DESYNC"
    assert t.classify(0, LIVE, "", wrote_slot2=True, wants_slot2=True)[0] == "OK"
    assert t.classify(0, LIVE, "", wrote_slot2=False, wants_slot2=False)[0] == "OK"


def row(name, rel, mode, verdict, stalls=0, guest=600):
    return "\t".join([name, rel, "night", mode, f"stalls={stalls}", verdict, "wall=700", f"guest={guest}", "rt_min=1.00", "rt_avg=1.00", ""])


def test_table_counts_per_release_and_reads_the_ps2_rows_too():
    rows = [t.parse_row(r) for r in (row("a", "us", "headless", "OK", 3), row("b", "us", "window", "DESYNC", 0, 1200), row("c", "us", "headless", "HANG", 1),
                                     row("d", "jp", "headless", "CRASH"), row("e", "jp", "window", "OK", 2))]
    lines = t.table(rows).splitlines()
    assert lines[2] == "| jp | 2 | 20 (10) | 1 / 2 | 0 | 1 | 0 |"
    assert lines[3] == "| us | 3 | 40 (20) | 2 / 4 | 1 | 0 | 1 |"


FAKE = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import os, re, sys, time
    mode = os.environ["FAKE_MODE"]
    ctl = [sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--control"]
    def speed(pictures, guest):
        print(f"3ds-run: [speed] guest {guest:.1f} s: 30.0 fps, 1.00x real time, {pictures:.1f} pictures shown", file=sys.stderr, flush=True)
    if mode == "crash":
        speed(50, 1); print("3ds-run: guest fault at pc 0x00100000", file=sys.stderr, flush=True); sys.exit(70)
    if mode == "ok":
        for i in range(3): speed(50, i); time.sleep(0.3)
        sys.exit(0)
    if mode == "hang":
        for i in range(400): speed(0.0, i); time.sleep(0.05)
        sys.exit(0)
    # desync: a wait times out, the side control file then asks for a picture and for the end
    print("3ds-run: control: waitmem TIMEOUT after 9000 frames (frame 9000): waitmem *0x4f5578+0x3dc 0x3f 9000f (the word is 0x00000062)", file=sys.stderr, flush=True)
    seen = 0
    for i in range(200):
        speed(50, i)
        text = open(ctl[1]).read()
        for m in re.findall(r"^shot (\\S+)$", text, re.M):
            if not os.path.exists(m):
                open(m, "wb").write(b"png"); print(f"3ds-run: window screenshot {m} 800x960 at 1.0 s, 9000 frames", file=sys.stderr, flush=True)
        if "quit" in text.split():
            sys.exit(0)
        time.sleep(0.1)
    sys.exit(0)
    """
)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    b = tmp_path / "inst"
    (b / "bin").mkdir(parents=True)
    (b / "game").mkdir()
    (b / "game" / "title.cxi").write_bytes(b"")
    (b / "bin" / "3ds-run").write_text(FAKE)
    (b / "bin" / "3ds-run").chmod(0o755)
    card = tmp_path / "card"
    (card / "files" / "TOA_000").mkdir(parents=True)
    (card / "files" / "TOA_000" / "TOA_000").write_bytes(b"x")
    monkeypatch.setattr(t.common, "dump_hung", lambda pid, out: "")

    def go(mode, flow="load-hall", *extra):
        monkeypatch.setenv("FAKE_MODE", mode)
        out = tmp_path / f"out-{mode}"
        rc = t.main(["us", flow, str(card), str(out), "--build", str(b), "--hang-s", "3", *extra])
        return rc, out, (out / "verdict.txt").read_text().split("\t")

    return go


@pytest.mark.skipif(sys.platform == "win32", reason="nice, ionice and SIGSTOP: the soak runs on Linux")
class TestRuns:
    def test_a_clean_run(self, fake):
        rc, out, row = fake("ok")
        assert rc == 0 and row[5] == "OK" and (out / "saves" / "files" / "TOA_000" / "TOA_000").exists()

    def test_a_crash(self, fake):
        rc, _, row = fake("crash")
        assert rc == 1 and row[5] == "CRASH" and "0x00100000" in row[-1]

    def test_a_run_that_stops_drawing_is_killed_as_a_hang(self, fake):
        rc, _, row = fake("hang")
        assert rc == 1 and row[5] == "HANG" and "no new picture" in row[-1]

    def test_a_desync_is_photographed_and_ends_the_run(self, fake):
        rc, out, row = fake("desync")
        assert rc == 1 and row[5] == "DESYNC"
        assert (out / "desync-1.png").read_bytes() == b"png"
        assert (out / "side.ctl").read_text().split() == ["shot", str(out / "desync-1.png"), "quit"]
