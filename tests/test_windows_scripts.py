"""scripts/windows/: the helpers that drive the Windows test machine (docs/platforms.md, M18-win). They need a Windows box with a console session, so
what is tested here is what can be: the shell driver parses and explains itself, and every PowerShell script parses (a syntax error would otherwise show only
on the box, after a sync)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

DIR = Path(__file__).resolve().parents[1] / "scripts" / "windows"
PS1 = sorted(DIR.glob("*.ps1"))
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


def test_scripts_exist():
    assert {p.name for p in PS1} >= {"win-console.ps1", "play.ps1", "desktop.ps1", "detach.ps1", "prepare.ps1", "setup-toolchain.ps1", "env.ps1", "routes-3ds.ps1", "routes-ps2.ps1", "check.ps1", "audio.ps1", "audio-loopback.ps1"}


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the driver runs on Linux (on Windows `bash` may be WSL)")
def test_box_driver_parses_and_prints_usage():
    box = DIR / "box.sh"
    assert subprocess.run(["bash", "-n", str(box)]).returncode == 0
    r = subprocess.run(["bash", str(box)], capture_output=True, text=True)
    assert r.returncode == 2 and "box.sh setup" in r.stdout and "box.sh prepare" in r.stdout


@pytest.mark.skipif(POWERSHELL is None, reason="no PowerShell")
@pytest.mark.parametrize("script", PS1, ids=lambda p: p.name)
def test_powershell_script_parses(script):
    code = (
        "$e = $null; $t = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:TOA_PS1, [ref]$t, [ref]$e); "
        "if ($e) { $e | % { $_.ToString() }; exit 1 }"
    )
    r = subprocess.run([POWERSHELL, "-NoProfile", "-Command", code], capture_output=True, text=True, env={**os.environ, "TOA_PS1": str(script)})
    assert r.returncode == 0, r.stdout + r.stderr

