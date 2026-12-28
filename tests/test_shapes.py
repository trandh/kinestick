"""Tests for all shape primitives, end effectors, presets, and CSS fallback rules."""

from __future__ import annotations

import pytest

from kinestick.emit_smil import emit_svg
from kinestick.presets.humanoid import build_humanoid_rig
from kinestick.presets.robotics import build_planar_arm_rig
from kinestick.shapes import EFFECTOR_TYPES, render_end_effector, render_shape


@pytest.mark.parametrize(
    "shape,expected_tag",
    [
        ({"type": "stroke", "width": 4, "role": "fg"}, "<line"),
        ({"type": "capsule", "width": 8, "role": "dim"}, "<rect"),
        ({"type": "tapered", "w0": 10, "w1": 6, "role": "fg"}, "<path"),
        ({"type": "rect", "width": 20, "height": 10, "rx": 2, "role": "muted"}, "<rect"),
        ({"type": "truss", "width": 10, "bays": 3, "bolts": True, "diagonals": True}, "<rect"),
        ({"type": "circle", "cx": 5, "cy": 0, "r": 4, "role": "accent"}, "<circle"),
        ({"type": "wedge", "length": 30, "angle_deg": 20, "role": "accent"}, "<polygon"),
        ({"type": "polygon", "points": [[0, -4], [20, 0], [0, 4]], "role": "fg"}, "<polygon"),
        ({"type": "path", "d": "M0 0L20 0L20 5Z", "role": "fg"}, "<path"),
        (
            {
                "type": "group",
                "flip_y": True,
                "offset": [2, 1],
                "rotate": 15,
                "children": [
                    {"type": "rect", "width": 18, "height": 6, "role": "muted"},
                    {"type": "circle", "cx": 0, "cy": 0, "r": 2.5, "role": "accent"},
                ],
            },
            "<g transform=",
        ),
    ],
)
def test_all_shape_primitives_render(shape: dict[str, object], expected_tag: str) -> None:
    svg, used = render_shape(shape, 30.0)
    assert expected_tag in svg
    assert used


@pytest.mark.parametrize("etype", sorted(EFFECTOR_TYPES))
def test_all_end_effectors_render(etype: str) -> None:
    svg, used = render_end_effector({"type": etype, "role": "fg", "open_angle_deg": 24})
    assert svg
    assert used


def test_presets_compile_with_hex_fallbacks_before_vars() -> None:
    robo_svg = emit_svg(build_planar_arm_rig())
    human_svg = emit_svg(build_humanoid_rig(hand_state="flat"))
    for svg in (robo_svg, human_svg):
        assert "fill:var(--ks-" in svg or "stroke:var(--ks-" in svg
        assert "fill:#" in svg
        assert "static-fallback" in svg
        assert "prefers-reduced-motion:reduce" in svg
