"""Tests for explosive easing curves and edge-clearing step_off_edge helper."""

from __future__ import annotations

import pytest

from kinestick import ease_accelerate, ease_fast_out, step_off_edge


def test_ease_accelerate_and_fast_out_endpoints_and_shape() -> None:
    assert ease_accelerate(0.0) == 0.0
    assert ease_accelerate(1.0) == 1.0
    assert ease_accelerate(-0.5) == 0.0
    assert ease_accelerate(1.5) == 1.0
    assert ease_accelerate(0.5) < 0.5  # slow start, builds into launch

    assert ease_fast_out(0.0) == 0.0
    assert ease_fast_out(1.0) == 1.0
    assert ease_fast_out(0.5) > 0.5  # fast start right off takeoff

    with pytest.raises(ValueError):
        ease_accelerate(0.5, power=0.5)
    with pytest.raises(ValueError):
        ease_fast_out(0.5, power=0.5)


def test_step_off_edge_clears_left_edge_before_dropping() -> None:
    start = (144.0, 93.0)
    end = (100.0, 120.0)
    edge_x = 124.0

    assert step_off_edge(start, end, 0.0, edge_x=edge_x) == start
    assert step_off_edge(start, end, 1.0, edge_x=edge_x) == end

    # During clearance phase, foot stays at or above start[1] (box top).
    for i in range(1, 55):
        x, y = step_off_edge(start, end, i / 100.0, edge_x=edge_x, clear_margin=10.0)
        assert y <= start[1] + 1e-9
        assert x <= start[0] + 1e-9

    # Once dropping begins (u >= clear_fraction), foot is strictly past edge_x.
    x_drop, y_drop = step_off_edge(start, end, 0.6, edge_x=edge_x, clear_margin=10.0)
    assert x_drop < edge_x
    assert y_drop > start[1]

    with pytest.raises(ValueError):
        step_off_edge(start, end, 0.5, edge_x=edge_x, clear_fraction=1.0)
