"""tools/ps2_walk.py against a made-up field: a point that walks the way the stick says under a turned camera, with dialogues, walls and map exits."""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import ps2_walk  # noqa: E402

SPEED = 560.0  # units per second


class Field:
    """Stands for `ps2_walk.Game`: takes the same commands and answers the camera reads."""

    def __init__(self, yaw: float = 0.0, at=(0.0, 0.0), dialogue: int = 0, wall=None, exits=()):
        self.x, self.z = at
        self.fx, self.fz = math.sin(yaw), -math.cos(yaw)
        self.dialogue = dialogue  # confirm presses before the stick moves him again
        self.wall = wall  # (x0, x1, z0, z1): a box that cannot be entered
        self.exits = list(exits)  # (x, z, radius, map)
        self.maps = ["a"]
        self.stick = (0.0, 0.0)
        self.pressed: list[str] = []

    def send(self, *commands: str):
        for c in commands:
            words = c.split()
            if words[0] == "gstick":
                self.stick = (float(words[1]), float(words[2]))
            elif words[0] == "gpress":
                self.pressed.append(words[1])
                self.dialogue = max(0, self.dialogue - 1)
            elif words[0] == "run":
                self._walk(float(words[1]))
        return ""

    def _walk(self, seconds: float):
        sx, sy = self.stick
        if self.dialogue or not (sx or sy):
            return
        dx = -self.fz * sx - self.fx * sy
        dz = self.fx * sx - self.fz * sy
        for _ in range(10):
            x, z = self.x + dx * SPEED * seconds / 10, self.z + dz * SPEED * seconds / 10
            if self.wall and self.wall[0] < x < self.wall[1] and self.wall[2] < z < self.wall[3]:
                return
            self.x, self.z = x, z
        for ex, ez, radius, name in self.exits:
            if math.hypot(self.x - ex, self.z - ez) < radius and self.maps[-1] != name:
                self.maps.append(name)

    def read(self, address: int, size: int) -> bytes:
        player, actor, body = ps2_walk.US[1], 0x1000000, 0x1200000
        if address == ps2_walk.US[2]:
            return struct.pack("<3f", self.x, 0.0, self.z)
        if address == player:
            return struct.pack("<I", actor)
        if address == actor + ps2_walk.BODY:
            return struct.pack("<I", body)
        if address == body + ps2_walk.POSITION:
            return struct.pack("<3f", self.x, 0.0, self.z)
        assert address == ps2_walk.US[0] and self.maps[-1] != ps2_walk.WORLD
        # The camera follows him but stops at x 1000, as at a map's edge.
        target = (min(self.x, 1000.0), 87.0, self.z)
        eye = (target[0] - self.fx * 1500, 800.0, target[2] - self.fz * 1500)
        return struct.pack("<7f", *eye, 0.0, *target)[:size]


@pytest.mark.parametrize("yaw", [0.0, 1.0, math.pi / 2, -2.5])
def test_goto_reaches_the_point_under_any_camera(yaw):
    field = Field(yaw)
    ps2_walk.Walker(field).goto(900.0, -1300.0)
    assert math.hypot(field.x - 900, field.z + 1300) <= 70
    assert field.stick == (0.0, 0.0) and not field.pressed


@pytest.mark.parametrize("yaw", [math.pi, 1.0, -2.5])
def test_goto_on_the_world_map_learns_which_way_up_leads(yaw):
    field = Field(yaw)
    field.maps = [ps2_walk.WORLD]
    ps2_walk.Walker(field).goto(2500.0, -3000.0)
    assert math.hypot(field.x - 2500, field.z + 3000) <= 70


def test_goto_reaches_a_point_the_camera_does_not_follow_to():
    field = Field()
    ps2_walk.Walker(field).goto(1600.0, -900.0)
    assert math.hypot(field.x - 1600, field.z + 900) <= 70


def test_exit_takes_the_prompt_at_its_point():
    field = Field()

    def press_examine(*commands):
        Field.send(field, *commands)
        if any(c.startswith("gpress") for c in commands) and math.hypot(field.x - 600, field.z) <= 70:
            field.maps.append("b")

    field.send = press_examine
    ps2_walk.Walker(field).do("exit", [600.0, 0.0, "b"])
    assert field.maps[-1] == "b"


def test_goto_confirms_a_dialogue_away_with_the_regions_button():
    field = Field(dialogue=4)
    ps2_walk.Walker(field, confirm="circle").goto(0.0, -800.0)
    assert math.hypot(field.x, field.z + 800) <= 70
    assert set(field.pressed) == {"circle"} and len(field.pressed) >= 4


def test_goto_gets_round_what_it_stands_against():
    field = Field(wall=(-150.0, 150.0, -700.0, -500.0))
    ps2_walk.Walker(field).goto(0.0, -1400.0, limit=120)
    assert math.hypot(field.x, field.z + 1400) <= 70


def test_exit_ends_at_the_map_and_goto_refuses_a_foreign_one():
    field = Field(exits=[(600.0, 0.0, 100.0, "b")])
    ps2_walk.Walker(field).do("exit", [600.0, 0.0, "b"])
    assert field.maps[-1] == "b" and field.stick == (0.0, 0.0)
    astray = Field(exits=[(600.0, 0.0, 100.0, "c")])
    with pytest.raises(ps2_walk.WalkError, match="map c"):
        ps2_walk.Walker(astray).goto(1200.0, 0.0)


def test_goto_gives_up_when_nothing_moves():
    with pytest.raises(ps2_walk.WalkError, match="did not reach"):
        ps2_walk.Walker(Field(dialogue=10_000)).goto(500.0, 0.0, limit=20)


def test_scene_stops_pressing_once_luke_walks():
    field = Field(dialogue=3)
    ps2_walk.Walker(field).scene()
    assert len(field.pressed) == 3


def test_route_file():
    text = "# c\nmap myu_d00e\ngoto 1 -2.5\ngoto 3 4 20 # r\nexit 5 6 next\nscene\npress confirm\n"
    assert ps2_walk.parse_route(text) == [("map", ["myu_d00e"]), ("goto", [1.0, -2.5]), ("goto", [3.0, 4.0, 20.0]), ("exit", [5.0, 6.0, "next"]),
                                          ("scene", []), ("press", ["confirm"])]
    for bad in ("fly 1 2", "goto 1", "exit 1 2", "goto a b"):
        with pytest.raises(ValueError, match="line 1"):
            ps2_walk.parse_route(bad)


@pytest.mark.parametrize("path", sorted((Path(__file__).resolve().parents[1] / "config" / "ps2-input" / "walk").glob("*.walk")), ids=lambda p: p.name)
def test_committed_routes_parse(path):
    assert ps2_walk.parse_route(path.read_text("utf-8"))
