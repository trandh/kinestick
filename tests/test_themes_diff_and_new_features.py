"""Tests for themes, mirror_of, floor_pin, constraint FABRIK, sheet, diff, and new examples."""

from __future__ import annotations

import json
import math
from pathlib import Path

from kinestick.cli import main
from kinestick.emit_smil import emit_svg
from kinestick.rig import THEMES, apply_theme, evaluate_rig
from kinestick.spec import load_spec, spec_to_rig
from kinestick.validator import validate_rig


def test_themes_apply_to_compiled_svg() -> None:
    root = Path(__file__).resolve().parents[1]
    rig = spec_to_rig(load_spec(root / "examples" / "specs" / "desk_lamp.json"))
    bp = apply_theme(rig, "blueprint")
    svg = emit_svg(bp)
    assert THEMES["blueprint"]["bg"] in svg
    assert THEMES["blueprint"]["accent"] in svg


def test_mirror_of_inherits_geometry_and_flips_y() -> None:
    spec = {
        "name": "MirroredArms",
        "bones": [
            {
                "id": "left",
                "length": 30,
                "origin": [100, 80],
                "angle": 0,
                "shape": {"type": "tapered", "w0": 10, "w1": 6},
            },
            {"id": "right", "mirror_of": "left", "angle": 180, "layer": -1},
        ],
    }
    rig = spec_to_rig(spec)
    by_id = rig.bone_map()
    assert by_id["right"].length == 30.0
    assert by_id["right"].flip_y is True
    assert by_id["right"].layer == -1
    assert by_id["right"].shape == by_id["left"].shape


def test_floor_pin_track_grounds_contact_bone_on_floor_y() -> None:
    spec = {
        "name": "AutoGrounded",
        "viewbox": [0, 0, 240, 160],
        "floor_y": 136,
        "bones": [
            {"id": "hip", "length": 30, "origin": [120, 60], "angle": -90},
            {
                "id": "leg",
                "parent": "hip",
                "parent_attach": "origin",
                "length": 50,
                "angle": 90,
                "shape": {"type": "capsule", "width": 6},
            },
        ],
        "tracks": [
            {
                "type": "floor_pin",
                "bone": "hip",
                "contact_bones": ["leg"],
                "clearance": 0.5,
            }
        ],
    }
    rig = spec_to_rig(spec)
    fr = evaluate_rig(rig, 0.0)
    # leg bottom = end.y + 3.0 should equal floor_y - 0.5 = 135.5
    assert math.isclose(fr.bone_end["leg"][1] + 3.0, 135.5, abs_tol=1e-4)
    assert not validate_rig(rig)


def test_fabrik_respect_limits_clamps_joint_angles() -> None:
    spec = {
        "name": "ClampedFabrik",
        "bones": [
            {
                "id": "a",
                "length": 25,
                "origin": [100, 120],
                "angle": -90,
                "angle_limits": [-120, -60],
            },
            {"id": "b", "parent": "a", "length": 25, "angle": -90, "angle_limits": [-30, 30]},
        ],
        "tracks": [
            {
                "type": "fabrik",
                "bones": ["a", "b"],
                "respect_limits": True,
                "keyframes": [
                    {"t": 0.0, "target": [180, 120]},
                    {"t": 1.0, "target": [180, 120]},
                ],
            }
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert not any(d.code == "ROM_VIOLATION" for d in diags)


def test_cli_sheet_diff_and_theme(tmp_path: Path, capsys) -> None:
    root = Path(__file__).resolve().parents[1]
    arm_spec = root / "examples" / "specs" / "robot_arm.json"
    lamp_spec = root / "examples" / "specs" / "desk_lamp.json"

    sheet_path = tmp_path / "sheet.svg"
    assert main(["sheet", str(lamp_spec), "-o", str(sheet_path), "--theme", "paper"]) == 0
    sheet_svg = sheet_path.read_text(encoding="utf-8")
    assert "t=0.00" in sheet_svg and "t=0.75" in sheet_svg
    assert THEMES["paper"]["bg"] in sheet_svg
    capsys.readouterr()

    assert main(["diff", str(arm_spec), str(lamp_spec), "--json"]) == 0
    diff = json.loads(capsys.readouterr().out)
    assert diff["ok"] is True
    assert "bytes_delta" in diff
    assert diff["max_pos_delta_px"] > 0
