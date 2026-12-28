"""Tests for local angle space, ROM limits/overrides, shape-aware floor, shadow, and gait."""

from __future__ import annotations

import math

from kinestick.emit_smil import emit_svg
from kinestick.presets.humanoid import build_humanoid_rig, build_walk_cycle_rig
from kinestick.rig import evaluate_rig
from kinestick.spec import rig_to_spec, spec_to_rig, validate_spec
from kinestick.validator import validate_rig, validate_svg


def test_local_angle_space_tracks_parent_rotation() -> None:
    spec = {
        "name": "LocalAngle",
        "bones": [
            {"id": "parent", "length": 30, "origin": [100, 80], "angle": -90},
            {
                "id": "child",
                "parent": "parent",
                "length": 20,
                "angle": 45,
                "angle_space": "local",
            },
        ],
    }
    fr = evaluate_rig(spec_to_rig(spec), 0.0)
    assert math.isclose(fr.bone_angle["parent"], -90.0, abs_tol=1e-6)
    assert math.isclose(fr.bone_angle["child"], -45.0, abs_tol=1e-6)


def test_rom_violation_and_overridable_humanoid_rom() -> None:
    # Default humanoid shin ROM rejects backward hyperextension (-30 deg relative).
    spec = {
        "name": "HyperKnee",
        "bones": [
            {"id": "thigh", "length": 25, "origin": [120, 80], "angle": 90},
            {
                "id": "shin",
                "parent": "thigh",
                "length": 24,
                "angle": 60,
                "angle_limits": [-2, 140],
            },
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert any(d.code == "ROM_VIOLATION" and d.bone == "shin" for d in diags)

    # Humanoid preset allows overriding or disabling ROM per joint (hyper-flexibility).
    rig_custom = build_humanoid_rig(
        rom_overrides={"shin": (-60.0, 170.0), "foot": None},
    )
    by_id = rig_custom.bone_map()
    assert by_id["shin"].angle_limits == (-60.0, 170.0)
    assert by_id["foot"].angle_limits is None
    assert "toe" in by_id and "far_toe" in by_id


def test_shape_aware_floor_collision_catches_thick_capsule() -> None:
    # Centerline is at y=132.0 (above floor_y=136.0), but capsule width=12 -> bottom y=138.0!
    spec = {
        "name": "ThickFootClip",
        "viewbox": [0, 0, 240, 160],
        "floor_y": 136,
        "bones": [
            {
                "id": "foot",
                "length": 10,
                "origin": [110, 132],
                "angle": 0,
                "shape": {"type": "capsule", "width": 12},
            }
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert any(d.code == "FLOOR_PENETRATION" and "shape bottom" in d.detail for d in diags)


def test_loop_seam_diagnostic_triggers_on_open_loop() -> None:
    spec = {
        "name": "OpenLoop",
        "bones": [{"id": "arm", "length": 20, "origin": [100, 80], "angle": 0}],
        "tracks": [
            {
                "type": "fk",
                "bone": "arm",
                "keyframes": [{"t": 0.0, "angle": 0}, {"t": 1.0, "angle": 60}],
            }
        ],
    }
    diags = validate_rig(spec_to_rig(spec))
    assert any(d.code == "LOOP_SEAM" for d in diags)


def test_walk_cycle_preset_has_toes_ankles_shadow_and_passes_all_gates() -> None:
    rig = build_walk_cycle_rig()
    spec = rig_to_spec(rig)
    validate_spec(spec)
    svg = emit_svg(rig)
    assert '<ellipse class="shadow"' in svg
    assert not validate_rig(rig)
    assert not validate_svg(svg)
