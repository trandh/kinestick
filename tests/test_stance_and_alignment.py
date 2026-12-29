"""Tests for locked-reach root solving, lead-lag phasing, stepping arcs, and alignment validators."""

from __future__ import annotations

import math

import pytest

from kinestick import (
    arc_lerp2,
    dist,
    flush_cap_offset,
    lead_lag,
    solve_root_y_for_reach,
    suggest_samples_for_budget,
    validate_cap_alignment,
    validate_chain_slack,
    validate_svg,
)


def test_solve_root_y_for_reach_exact_and_clamped() -> None:
    target = (129.0, 135.0)
    y = solve_root_y_for_reach(91.5, target, 49.0)
    assert math.isclose(dist((91.5, y), target), 49.0, abs_tol=1e-6)
    assert y < target[1]

    # Opposite sign selects lower point
    y_down = solve_root_y_for_reach(91.5, target, 49.0, up_sign=1.0)
    assert y_down > target[1]
    assert math.isclose(dist((91.5, y_down), target), 49.0, abs_tol=1e-6)

    # Beyond horizontal reach clamps to min_dy
    y_clamped = solve_root_y_for_reach(200.0, target, 49.0, min_dy=10.0)
    assert y_clamped == pytest.approx(125.0)

    with pytest.raises(ValueError, match="non-negative"):
        solve_root_y_for_reach(0.0, target, -1.0)


def test_lead_lag_endpoints_and_ordering() -> None:
    assert lead_lag(0.0) == (0.0, 0.0)
    assert lead_lag(1.0) == (1.0, 1.0)

    lead, lag = lead_lag(0.4, power=2.0)
    assert lead == pytest.approx(0.64)
    assert lag == pytest.approx(0.16)
    assert lead > lag

    # Clamps outside [0, 1]
    assert lead_lag(-0.5) == (0.0, 0.0)
    assert lead_lag(1.5) == (1.0, 1.0)

    with pytest.raises(ValueError, match=">= 1.0"):
        lead_lag(0.5, power=0.5)


def test_arc_lerp2_endpoints_and_lift() -> None:
    start = (111.0, 135.0)
    end = (69.0, 135.0)
    assert arc_lerp2(start, end, 0.0, height=3.5) == start
    assert arc_lerp2(start, end, 1.0, height=3.5) == end

    mid = arc_lerp2(start, end, 0.5, height=3.5)
    assert mid[0] == pytest.approx(90.0)
    assert mid[1] == pytest.approx(131.5)

    mid_down = arc_lerp2(start, end, 0.5, height=3.5, up_sign=1.0)
    assert mid_down[1] == pytest.approx(138.5)


def test_flush_cap_offset_and_validate_cap_alignment() -> None:
    assert flush_cap_offset(5.5, 3.0) == pytest.approx(1.25)
    assert flush_cap_offset(3.0, 5.5) == 0.0

    # Protruding shoulder cap (surface 1.2px below joint center)
    diags = validate_cap_alignment(
        joint_pos=50.0,
        surface_pos=51.2,
        limb_stroke_w=5.5,
        body_stroke_w=3.0,
        label="shoulder",
    )
    assert len(diags) == 1
    assert diags[0].code == "CAP_PROTRUSION"
    assert diags[0].severity == "warning"
    assert "1.25" in diags[0].hint

    # Flush shoulder cap (surface 1.3px above joint center)
    ok = validate_cap_alignment(
        joint_pos=50.0,
        surface_pos=48.7,
        limb_stroke_w=5.5,
        body_stroke_w=3.0,
        label="shoulder",
    )
    assert ok == []


def test_validate_chain_slack() -> None:
    # Excessive slack (frog-crouch standing pose)
    diags = validate_chain_slack((111.5, 95.0), (82.0, 135.0), 29.0, 28.0, label="left_leg")
    assert len(diags) == 1
    assert diags[0].code == "CHAIN_SLACK"
    assert diags[0].severity == "warning"

    # Taut standing leg
    ok = validate_chain_slack((111.5, 86.0), (111.0, 135.0), 25.0, 24.0, label="left_leg")
    assert ok == []


def test_suggest_samples_for_budget_and_validate_svg_hint() -> None:
    assert suggest_samples_for_budget(19_000, 20_480, 24) is None
    est = suggest_samples_for_budget(20_612, 20_480, 24)
    assert est is not None
    assert 6 <= est < 24
    assert suggest_samples_for_budget(90_000, 20_480, 24) is None
    assert suggest_samples_for_budget(21_000, 20_480, 6) is None

    tiny_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 160">'
        '<g class="static-fallback"></g>'
        + ("<!--" + "x" * 20000 + "-->")
        + "</svg>"
    )
    diags = validate_svg(tiny_svg, max_bytes=15_360, current_samples=24)
    budget = [d for d in diags if d.code == "FILE_SIZE_BUDGET"]
    assert len(budget) == 1
    assert "from 24 to" in budget[0].hint
