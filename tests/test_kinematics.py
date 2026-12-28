"""Tests for pure-stdlib 2D kinematics solvers and angle unwrapping."""

from __future__ import annotations

import math

from kinestick.kinematics import (
    clamp_above_floor,
    dist,
    fk,
    solve_fabrik,
    solve_ik_2bone,
    solve_pinned_chain,
    unwrap_angles,
)


def test_fk_basic_angles() -> None:
    x, y = fk((10.0, 20.0), 50.0, 0.0)
    assert math.isclose(x, 60.0, abs_tol=1e-6)
    assert math.isclose(y, 20.0, abs_tol=1e-6)
    x2, y2 = fk((0.0, 0.0), 10.0, 90.0)
    assert math.isclose(x2, 0.0, abs_tol=1e-6)
    assert math.isclose(y2, 10.0, abs_tol=1e-6)


def test_solve_ik_2bone_preserves_lengths() -> None:
    root = (50.0, 100.0)
    target = (95.0, 72.0)
    l1, l2 = 40.0, 35.0
    joint, end = solve_ik_2bone(root, target, l1, l2, bend_sign=-1, soft_limit=1.0)
    assert math.isclose(dist(root, joint), l1, abs_tol=1e-4)
    assert math.isclose(dist(joint, end), l2, abs_tol=1e-4)
    assert math.isclose(dist(end, target), 0.0, abs_tol=1e-3)


def test_solve_ik_2bone_unreachable_stretches_cleanly() -> None:
    root = (0.0, 0.0)
    target = (200.0, 0.0)
    joint, end = solve_ik_2bone(root, target, 30.0, 20.0, bend_sign=1, soft_limit=1.0)
    assert math.isclose(dist(root, joint), 30.0, abs_tol=1e-3)
    assert math.isclose(dist(joint, end), 20.0, abs_tol=1e-3)
    assert dist(root, end) <= 50.0


def test_solve_fabrik_reaches_and_preserves_lengths() -> None:
    pts = [(0.0, 0.0), (20.0, 0.0), (40.0, 0.0), (60.0, 0.0)]
    lengths = [20.0, 20.0, 20.0]
    target = (35.0, 30.0)
    solved = solve_fabrik(pts, lengths, target, anchor_root=True, tol=0.05, max_iter=20)
    assert math.isclose(dist(solved[0], pts[0]), 0.0, abs_tol=1e-6)
    assert dist(solved[-1], target) <= 0.1
    for i, seg_len in enumerate(lengths):
        assert math.isclose(dist(solved[i], solved[i + 1]), seg_len, abs_tol=1e-3)


def test_solve_pinned_chain_and_floor_clamp() -> None:
    pts = [(0.0, 100.0), (20.0, 125.0), (40.0, 100.0)]
    lengths = [32.0156, 32.0156]
    pinned = solve_pinned_chain(pts, lengths, (0.0, 100.0), (40.0, 100.0))
    assert math.isclose(dist(pinned[0], (0.0, 100.0)), 0.0, abs_tol=1e-3)
    assert math.isclose(dist(pinned[-1], (40.0, 100.0)), 0.0, abs_tol=0.1)

    clamped = clamp_above_floor([(0.0, 100.0), (20.0, 125.0), (40.0, 100.0)], floor_y=110.0)
    assert all(p[1] <= 110.0 + 1e-6 for p in clamped)


def test_unwrap_angles_avoids_360_jump() -> None:
    raw = [170.0, 179.0, -175.0, -165.0]
    unwrapped = unwrap_angles(raw)
    assert unwrapped == [170.0, 179.0, 185.0, 195.0]
    for a, b in zip(unwrapped, unwrapped[1:], strict=False):
        assert abs(b - a) < 180.0
