"""Tests for spline interpolation, PROP_TELEPORT, new presets, viewer, MCP, and CLI DX."""

from __future__ import annotations

import io
import json
from pathlib import Path

from kinestick.cli import main
from kinestick.emit_smil import emit_svg
from kinestick.mcp_server import handle_tool_call
from kinestick.presets.humanoid import build_run_cycle_rig, build_sit_to_stand_rig
from kinestick.presets.quadruped import build_quadruped_rig
from kinestick.rig import evaluate_rig
from kinestick.spec import load_spec, rig_to_spec, spec_to_rig, validate_spec
from kinestick.validator import validate_rig, validate_svg


def test_spline_interpolation_smoothly_curves_between_keyframes() -> None:
    spec = {
        "name": "SplineTest",
        "bones": [{"id": "a", "length": 20, "origin": [100, 80], "angle": 0}],
        "tracks": [
            {
                "type": "fk",
                "bone": "a",
                "keyframes": [
                    {"t": 0.0, "angle": 0, "easing": "spline"},
                    {"t": 0.5, "angle": 60, "easing": "spline"},
                    {"t": 1.0, "angle": 0, "easing": "spline"},
                ],
            }
        ],
    }
    rig = spec_to_rig(spec)
    mid = evaluate_rig(rig, 0.25).bone_angle["a"]
    assert 20.0 < mid < 45.0


def test_prop_teleport_diagnostic_detects_magnetic_grab() -> None:
    spec = {
        "name": "TeleportProp",
        "viewbox": [0, 0, 240, 160],
        "floor_y": 136,
        "bones": [{"id": "arm", "length": 20, "origin": [100, 80], "angle": 0}],
        "props": [
            {
                "id": "box",
                "pos": [150, 120],
                "shape": {"type": "rect", "x": -5, "y": -5, "width": 10, "height": 10},
            }
        ],
        "tracks": [
            {
                "type": "prop_attach",
                "prop": "box",
                "keyframes": [
                    {"t": 0.0, "attached": False, "pos": [150, 120]},
                    {"t": 0.5, "attached": True, "bone": "arm"},
                    {"t": 1.0, "attached": True, "bone": "arm"},
                ],
            }
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert any(d.code == "PROP_TELEPORT" and d.bone == "box" for d in diags)


def test_new_presets_compile_and_pass_spec_gate() -> None:
    for rig in (
        build_run_cycle_rig(),
        build_sit_to_stand_rig(),
        build_quadruped_rig(gait="walk"),
        build_quadruped_rig(gait="trot"),
    ):
        spec = rig_to_spec(rig)
        validate_spec(spec)
        svg = emit_svg(rig)
        assert not validate_svg(svg, max_bytes=20_480)


def test_cli_inspect_init_view_and_stdin_pipe(tmp_path: Path, capsys, monkeypatch) -> None:
    # init template -> file
    tpl_path = tmp_path / "quad.json"
    assert main(["init", "quadruped", "-o", str(tpl_path)]) == 0
    assert tpl_path.exists()
    capsys.readouterr()

    # inspect exact pose
    assert main(["inspect", str(tpl_path), "--t", "0.25", "--json"]) == 0
    insp = json.loads(capsys.readouterr().out)
    assert insp["ok"] is True
    assert "pelvis" in insp["bones"]

    # view HTML
    html_path = tmp_path / "viewer.html"
    assert main(["view", str(tpl_path), "-o", str(html_path)]) == 0
    assert "--ks-fg" in html_path.read_text(encoding="utf-8")
    capsys.readouterr()

    # stdin -> stdout compile
    monkeypatch.setattr("sys.stdin", io.StringIO(tpl_path.read_text(encoding="utf-8")))
    assert main(["compile", "-", "-o", "-"]) == 0
    svg_out = capsys.readouterr().out
    assert svg_out.startswith("<svg ")


def test_mcp_tool_handlers() -> None:
    schema = handle_tool_call("kinestick_schema", {})
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"

    init_res = handle_tool_call("kinestick_init", {"template": "robot-arm"})
    assert init_res["ok"] is True
    spec = init_res["spec"]

    insp_res = handle_tool_call("kinestick_inspect", {"spec": spec, "t": 0.5})
    assert insp_res["ok"] is True
    assert "link_3" in insp_res["bones"]

    comp_res = handle_tool_call("kinestick_compile", {"spec": spec})
    assert comp_res["ok"] is True
    assert comp_res["svg"].startswith("<svg ")

    val_res = handle_tool_call("kinestick_validate", {"svg": comp_res["svg"]})
    assert val_res["ok"] is True

    # Ensure existing robot_arm.json passes PROP_TELEPORT cleanly.
    root = Path(__file__).resolve().parents[1]
    arm_spec = load_spec(root / "examples" / "specs" / "robot_arm.json")
    assert not validate_rig(spec_to_rig(arm_spec))
