"""Tests for structured validator diagnostics and CLI subcommands/exit codes."""

from __future__ import annotations

import json
from pathlib import Path

from kinestick.cli import main
from kinestick.emit_smil import emit_svg
from kinestick.spec import spec_to_rig
from kinestick.validator import validate_rig, validate_svg


def test_validator_triggers_viewbox_clip_and_floor_penetration() -> None:
    spec = {
        "name": "ClipAndFloor",
        "viewbox": [0, 0, 100, 100],
        "floor_y": 80,
        "bones": [
            {
                "id": "out",
                "length": 60,
                "origin": [85, 75],
                "angle": 45,
                "shape": {"type": "stroke"},
            },
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    codes = {d.code for d in diags}
    assert "VIEWBOX_CLIP" in codes
    assert "FLOOR_PENETRATION" in codes
    for d in diags:
        payload = d.to_dict()
        assert set(payload.keys()) == {"code", "severity", "bone", "t", "detail", "hint"}


def test_validator_triggers_ik_unreachable() -> None:
    spec = {
        "name": "Unreachable",
        "viewbox": [0, 0, 240, 160],
        "floor_y": 136,
        "bones": [
            {"id": "a", "length": 20, "origin": [50, 80]},
            {"id": "b", "parent": "a", "length": 20},
        ],
        "tracks": [
            {
                "type": "ik_2bone",
                "bones": ["a", "b"],
                "keyframes": [{"t": 0.0, "target": [150, 80]}, {"t": 1.0, "target": [150, 80]}],
            }
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert any(d.code == "IK_UNREACHABLE" and "shortfall" in d.detail for d in diags)


def test_validator_triggers_file_size_budget_and_smil_invalid() -> None:
    spec = {
        "name": "Tiny",
        "bones": [{"id": "a", "length": 20, "origin": [50, 50], "shape": {"type": "stroke"}}],
    }
    svg = emit_svg(spec_to_rig(spec))
    budget_diags = validate_svg(svg, max_bytes=100)
    assert any(d.code == "FILE_SIZE_BUDGET" for d in budget_diags)

    bad_smil = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<g><animateTransform attributeName="transform" type="rotate" '
        'values="0;10;20" keyTimes="0;0.5;0.5;1;" dur="1s"/></g></svg>'
    )
    smil_diags = validate_svg(bad_smil)
    assert any(d.code == "SMIL_INVALID" for d in smil_diags)


def test_cli_subcommands_and_exit_codes(tmp_path: Path, capsys) -> None:
    # schema
    assert main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"

    # compile valid spec
    spec_path = tmp_path / "ok.json"
    spec_path.write_text(
        json.dumps(
            {
                "name": "OK",
                "viewbox": [0, 0, 240, 160],
                "floor_y": 136,
                "bones": [
                    {
                        "id": "a",
                        "length": 30,
                        "origin": [100, 80],
                        "angle": 0,
                        "shape": {"type": "capsule"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    out_svg = tmp_path / "ok.svg"
    assert main(["compile", str(spec_path), "-o", str(out_svg), "--validate", "--json"]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["ok"] is True
    assert out_svg.exists()

    # validate existing SVG
    assert main(["validate", str(out_svg), "--json"]) == 0
    vres = json.loads(capsys.readouterr().out)
    assert vres["ok"] is True

    # compile invalid budget -> exit code 1
    assert (
        main(
            [
                "compile",
                str(spec_path),
                "-o",
                str(out_svg),
                "--validate",
                "--json",
                "--max-bytes",
                "50",
            ]
        )
        == 1
    )
    bres = json.loads(capsys.readouterr().out)
    assert bres["ok"] is False
    assert any(d["code"] == "FILE_SIZE_BUDGET" for d in bres["diagnostics"])

    # compile malformed spec -> exit code 2
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(
        json.dumps({"name": "Bad", "unknown": 1, "bones": [{"id": "a", "length": 5}]}),
        encoding="utf-8",
    )
    assert main(["compile", str(bad_path), "-o", str(out_svg), "--json"]) == 2
    eres = json.loads(capsys.readouterr().out)
    assert eres["ok"] is False
    assert eres["diagnostics"][0]["code"] == "UNKNOWN_FIELD"

    # render-examples --validate --json -> exit code 0
    assert main(["render-examples", "--validate", "--json"]) == 0
    rres = json.loads(capsys.readouterr().out)
    assert rres["ok"] is True
    assert rres["count"] >= 6
