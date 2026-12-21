import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ps2_config  # noqa: E402


def test_executable_and_overlays_in_order():
    cfg = ps2_config.to_cfg(tomllib.loads(
        'release = "x"\n[executable]\npath = "A_1.00"\n'
        '[[overlay]]\nname = "btl"\npath = "R.CVM|/B.OVL"\n[[overlay]]\nname = "m"\npath = "R.CVM|/M.OVL"\n'))
    assert [l for l in cfg.splitlines() if not l.startswith("#")] == ["exe A_1.00", "overlay btl R.CVM|/B.OVL", "overlay m R.CVM|/M.OVL"]


@pytest.mark.parametrize("text", [
    'release = "x"\n',
    '[executable]\npath = "A"\n[[overlay]]\nname = "a b"\npath = "P"\n',
    '[executable]\npath = "A"\n[[overlay]]\nname = "a"\npath = "P"\n[[overlay]]\nname = "a"\npath = "Q"\n',
    '[executable]\npath = "A"\n[[overlay]]\nname = "a"\n',
])
def test_bad_config_is_refused(text):
    with pytest.raises(ValueError):
        ps2_config.to_cfg(tomllib.loads(text))


@pytest.mark.parametrize("name", ["ps2-us", "ps2-jp"])
def test_shipped_configs_convert(name):
    cfg = ps2_config.to_cfg(tomllib.loads((ROOT / "config" / f"{name}.toml").read_text()))
    assert cfg.count("\nexe ") == 1 and "overlay " in cfg
