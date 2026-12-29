"""Unit tests for front-view foreshortened IK, quad checks, occlusion caps, and plyo tempos."""

from __future__ import annotations

import math

import pytest

from kinestick import (
    is_quad_self_intersecting,
    quad_winding_sign,
    smooth_ramp,
    solve_ik_2bone,
    solve_ik_2bone_foreshortened,
    validate_quad,
)
from kinestick.emit_smil import format_occlusion_cap
from kinestick.presets.plyo import (
    tempo_plyo_broad_jump,
    tempo_plyo_hop_stick,
    tempo_plyo_snap_down,
)


def test_solve_ik_2bone_foreshortened_zero_matches_standard() -> None:
    root = (100.0, 90.0)
    target = (102.0, 130.0)
    k0, e0 = solve_ik_2bone(root, target, 25.0, 24.0, bend_sign=-1)
    k1, e1 = solve_ik_2bone_foreshortened(root, target, 25.0, 24.0, foreshorten=0.0, bend_sign=-1)
    assert math.isclose(k0[0], k1[0], abs_tol=1e-9)
    assert math.isclose(k0[1], k1[1], abs_tol=1e-9)
    assert e0 == e1


def test_solve_ik_2bone_foreshortened_one_aligns_on_axis() -> None:
    root = (100.0, 90.0)
    target = (100.0, 130.0)
    k_ik, _ = solve_ik_2bone(root, target, 25.0, 24.0, bend_sign=-1)
    k_fwd, e_fwd = solve_ik_2bone_foreshortened(
        root, target, 25.0, 24.0, foreshorten=1.0, bend_sign=-1, bias_x=1.5
    )
    assert abs(k_fwd[0] - 101.5) < 1e-6
    assert abs(k_ik[0] - 100.0) > 8.0
    assert e_fwd == target


def test_smooth_ramp_rising_falling_and_degenerate() -> None:
    assert smooth_ramp(0.1, 0.2, 0.4) == 0.0
    assert math.isclose(smooth_ramp(0.3, 0.2, 0.4), 0.5)
    assert smooth_ramp(0.5, 0.2, 0.4) == 1.0
    assert smooth_ramp(0.5, 0.4, 0.2) == 0.0
    assert math.isclose(smooth_ramp(0.3, 0.4, 0.2), 0.5)
    assert smooth_ramp(0.1, 0.4, 0.2) == 1.0
    assert smooth_ramp(0.2, 0.2, 0.2) == 1.0


def test_quad_winding_and_swapped_torso_detection() -> None:
    tl, tr, br, bl = (90.0, 60.0), (110.0, 60.0), (108.0, 90.0), (92.0, 90.0)
    assert not is_quad_self_intersecting(tl, tr, br, bl)
    assert quad_winding_sign(tl, tr, br, bl) > 0.0
    assert validate_quad(tl, tr, br, bl, label="torso", expected_sign=1.0) == []

    # Swapped bottom/top bowtie: (bl, br, tr, tl) -> inverted winding; (tl, tr, bl, br) -> self-intersecting!
    assert is_quad_self_intersecting(tl, tr, bl, br)
    twisted = validate_quad(tl, tr, bl, br, label="torso")
    assert len(twisted) == 1 and twisted[0].code == "QUAD_TWISTED"

    inverted = validate_quad(bl, br, tr, tl, label="torso", expected_sign=1.0)
    assert len(inverted) == 1 and inverted[0].code == "QUAD_INVERTED"


def test_format_occlusion_cap_emits_compact_overlay_or_empty() -> None:
    pts = [[(10.0, 20.0), (12.0, 40.0), (14.0, 60.0)]] * 3
    assert format_occlusion_cap("thigh", pts, [0.0, 0.0, 0.0], "1.9s") == ""

    svg = format_occlusion_cap("thigh", pts, [0.0, 1.0, 0.0], "1.9s")
    assert '<path class="thigh"' in svg
    assert 'attributeName="opacity"' in svg
    assert 'attributeName="d"' not in svg  # identical polylines omit redundant d animation

    with pytest.raises(ValueError):
        format_occlusion_cap("thigh", pts, [0.0, 1.0], "1.9s")


def test_plyo_tempo_presets_separate_flight_from_ground_absorb() -> None:
    # Broad jump: absorb must stay strictly 0 during flight (t < 0.52)
    for step in range(52):
        fr = tempo_plyo_broad_jump(step / 100.0)
        assert fr["absorb"] == 0.0
    assert tempo_plyo_broad_jump(0.45)["reach"] > 0.8
    assert tempo_plyo_broad_jump(0.68)["absorb"] > 0.8
    assert tempo_plyo_broad_jump(0.0)["air"] == 0.0
    assert tempo_plyo_broad_jump(1.0)["air"] == 0.0

    # Hop-and-stick: airborne at 0.25, absorbed on ground at 0.55
    assert tempo_plyo_hop_stick(0.25)["air"] > 0.8
    assert tempo_plyo_hop_stick(0.25)["absorb"] == 0.0
    assert tempo_plyo_hop_stick(0.55)["absorb"] > 0.8

    # Snap-down: crisp hold around t=0.5, resets cleanly at loop ends
    assert tempo_plyo_snap_down(0.0)["snap"] == 0.0
    assert tempo_plyo_snap_down(0.5) == {"snap": 1.0, "hold": 1.0}
    assert tempo_plyo_snap_down(1.0)["snap"] == 0.0
