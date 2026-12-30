"""Pure-stdlib 2D kinematics: FK, analytical 2-bone IK, FABRIK, and angle unwrapping.

Coordinate convention: SVG user space (+x right, +y down).
Angles in degrees: 0 = right (+x), 90 = down (+y), -90 = up (-y), 180 = left (-x).
Zero domain-specific or humanoid assumptions.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Vec2 = tuple[float, float]


def add(a: Vec2, b: Vec2) -> Vec2:
    """Return vector sum a + b."""
    return (a[0] + b[0], a[1] + b[1])


def sub(a: Vec2, b: Vec2) -> Vec2:
    """Return vector difference a - b."""
    return (a[0] - b[0], a[1] - b[1])


def lerp(a: float, b: float, t: float) -> float:
    """Linearly interpolate between scalars a and b at fraction t."""
    return a + (b - a) * t


def lerp2(a: Vec2, b: Vec2, t: float) -> Vec2:
    """Linearly interpolate between 2D points a and b at fraction t."""
    return (lerp(a[0], b[0], t), lerp(a[1], b[1], t))


def dist(a: Vec2, b: Vec2) -> float:
    """Return Euclidean distance between points a and b."""
    return math.hypot(b[0] - a[0], b[1] - a[1])


def bone_angle_deg(a: Vec2, b: Vec2) -> float:
    """Return world angle in degrees from point a to point b."""
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def fk(root: Vec2, length: float, angle_deg: float) -> Vec2:
    """Compute distal endpoint from root, bone length, and world angle in degrees."""
    rad = math.radians(angle_deg)
    return (root[0] + length * math.cos(rad), root[1] + length * math.sin(rad))


def wrap_angle_deg(angle_deg: float) -> float:
    """Wrap an angle in degrees into (-180, 180]."""
    a = (float(angle_deg) + 180.0) % 360.0 - 180.0
    return 180.0 if a == -180.0 else a


def unwrap_angles(angles: Sequence[float]) -> list[float]:
    """Unwrap consecutive degree angles so rotations never jump +-360 across +-180 deg."""
    if not angles:
        return []
    out = [float(angles[0])]
    for a in angles[1:]:
        prev = out[-1]
        delta = ((float(a) - prev + 180.0) % 360.0) - 180.0
        out.append(prev + delta)
    return out


def solve_ik_2bone(
    root: Vec2,
    target: Vec2,
    l1: float,
    l2: float,
    bend_sign: int = 1,
    soft_limit: float = 0.985,
) -> tuple[Vec2, Vec2]:
    """Analytical 2-bone IK solver with optional asymptotic soft-limit clamping.

    Returns (joint, end) preserving exact bone lengths l1 and l2.
    In SVG coordinates (+x right, +y down), perpendicular (-uy, ux) points 90 deg CW.
    Set soft_limit=1.0 to disable soft-limit clamping (hard clamp only).
    """
    dx = target[0] - root[0]
    dy = target[1] - root[1]
    d_raw = math.hypot(dx, dy)
    if d_raw < 1e-6:
        dx, dy, d_raw = 0.0, 1.0, 1.0
    ux = dx / d_raw
    uy = dy / d_raw

    min_d = abs(l1 - l2) + 1e-3
    hard_max = (l1 + l2) - 1e-3
    if 0.0 < soft_limit < 1.0:
        limit_d = hard_max * soft_limit
        if d_raw > limit_d:
            headroom = max(hard_max - limit_d, 1e-6)
            d = limit_d + headroom * math.tanh((d_raw - limit_d) / headroom)
        else:
            d = d_raw
    else:
        d = d_raw
    d = max(min_d, min(hard_max, d))

    a = (l1 * l1 - l2 * l2 + d * d) / (2.0 * d)
    h_sq = max(0.0, l1 * l1 - a * a)
    h = math.sqrt(h_sq)

    mx = root[0] + a * ux
    my = root[1] + a * uy

    sign = 1 if bend_sign >= 0 else -1
    px = -uy * sign
    py = ux * sign

    joint = (mx + h * px, my + h * py)
    end = (root[0] + d * ux, root[1] + d * uy)
    return joint, end


def _place_along(origin: Vec2, toward: Vec2, length: float) -> Vec2:
    """Place a point at exact `length` from `origin` in the direction of `toward`."""
    dx = toward[0] - origin[0]
    dy = toward[1] - origin[1]
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return (origin[0] + length, origin[1])
    scale = length / d
    return (origin[0] + dx * scale, origin[1] + dy * scale)


def solve_fabrik(
    points: Sequence[Vec2],
    lengths: Sequence[float],
    target: Vec2,
    anchor_root: bool = True,
    tol: float = 0.05,
    max_iter: int = 12,
) -> list[Vec2]:
    """Solve a 2D kinematic chain with FABRIK preserving exact segment lengths.

    Args:
        points: Initial joint positions [p0, p1, ..., pn] (len >= 2).
        lengths: Segment lengths [l0, ..., l_{n-1}] where len(lengths) == len(points) - 1.
        target: Desired position for the end effector points[-1].
        anchor_root: If True, keep points[0] pinned to its initial position.
        tol: Distance tolerance for early termination.
        max_iter: Maximum forward/backward iterations.
    """
    n = len(points)
    if n < 2:
        return [(float(p[0]), float(p[1])) for p in points]
    if len(lengths) != n - 1:
        raise ValueError(f"Expected {n - 1} segment lengths for {n} points, got {len(lengths)}")

    pts: list[Vec2] = [(float(p[0]), float(p[1])) for p in points]
    root = pts[0]
    total_len = sum(lengths)

    if anchor_root and dist(root, target) >= total_len:
        out = [root]
        for seg_len in lengths:
            out.append(_place_along(out[-1], target, seg_len))
        return out

    for _ in range(max_iter):
        # Forward reaching pass: pull end effector to target and propagate toward root.
        pts[-1] = (float(target[0]), float(target[1]))
        for i in range(n - 2, -1, -1):
            pts[i] = _place_along(pts[i + 1], pts[i], lengths[i])

        if not anchor_root:
            return pts

        # Backward reaching pass: re-pin root and propagate toward end effector.
        pts[0] = root
        for i in range(n - 1):
            pts[i + 1] = _place_along(pts[i], pts[i + 1], lengths[i])

        if dist(pts[-1], target) <= tol:
            break

    return pts


def solve_pinned_chain(
    points: Sequence[Vec2],
    lengths: Sequence[float],
    root_pin: Vec2,
    end_pin: Vec2,
    tol: float = 0.05,
    max_iter: int = 16,
) -> list[Vec2]:
    """Solve a chain with both endpoints pinned while preserving exact segment lengths."""
    pts: list[Vec2] = [(float(p[0]), float(p[1])) for p in points]
    if pts:
        pts[0] = (float(root_pin[0]), float(root_pin[1]))
    return solve_fabrik(pts, lengths, end_pin, anchor_root=True, tol=tol, max_iter=max_iter)


def _reflect_across_line(p: Vec2, a: Vec2, b: Vec2) -> Vec2:
    """Reflect point `p` across the infinite line through `a` and `b`."""
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    denom = dx * dx + dy * dy
    if denom < 1e-9:
        return p
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / denom
    proj_x = a[0] + t * dx
    proj_y = a[1] + t * dy
    return (2.0 * proj_x - p[0], 2.0 * proj_y - p[1])


def clamp_above_floor(
    pts: Sequence[Vec2],
    floor_y: float,
    lengths: Sequence[float] | None = None,
) -> list[Vec2]:
    """Soft-project intermediate joints above `floor_y` while preserving segment lengths."""
    n = len(pts)
    if n < 3:
        return [(p[0], min(p[1], floor_y)) for p in pts]

    seg_lens = (
        list(lengths) if lengths is not None else [dist(pts[i], pts[i + 1]) for i in range(n - 1)]
    )
    out: list[Vec2] = [(float(p[0]), float(p[1])) for p in pts]

    if n == 3 and out[1][1] > floor_y:
        reflected = _reflect_across_line(out[1], out[0], out[2])
        if reflected[1] <= floor_y:
            out[1] = reflected
            return out

    if not any(out[i][1] > floor_y for i in range(1, n - 1)):
        return out

    root = out[0]
    end = out[-1]
    for _ in range(8):
        changed = False
        for i in range(1, n - 1):
            if out[i][1] > floor_y:
                out[i] = (out[i][0], floor_y)
                changed = True
        if not changed:
            break
        out = solve_pinned_chain(out, seg_lens, root, end, tol=0.05, max_iter=6)

    for i in range(1, n - 1):
        if out[i][1] > floor_y:
            out[i] = (out[i][0], floor_y)
    return out


# --- Easing functions (all map t in [0, 1] -> [0, 1]) ---


def ease_linear(t: float) -> float:
    """Linear ramp clamped to [0, 1]."""
    return max(0.0, min(1.0, t))


def ease_in(t: float) -> float:
    """Quadratic ease-in."""
    u = max(0.0, min(1.0, t))
    return u * u


def ease_out(t: float) -> float:
    """Quadratic ease-out."""
    u = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - u) * (1.0 - u)


def ease_in_out(t: float) -> float:
    """Smooth cosine ease in-out for t in [0, 1]."""
    u = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * u)


def ease_smoothstep(t: float) -> float:
    """Cubic Hermite smoothstep."""
    u = max(0.0, min(1.0, t))
    return u * u * (3.0 - 2.0 * u)


def ease_hold(t: float) -> float:
    """Step hold (stays at 0 until t >= 1)."""
    return 1.0 if t >= 1.0 else 0.0


EASING_FUNCS = {
    "linear": ease_linear,
    "ease_in": ease_in,
    "ease_out": ease_out,
    "ease_in_out": ease_in_out,
    "smoothstep": ease_smoothstep,
    "hold": ease_hold,
    "spline": ease_linear,  # handled via Catmull-Rom in rig interpolation
}


def apply_easing(name: str, t: float) -> float:
    """Apply a named easing curve to local progress t in [0, 1]."""
    fn = EASING_FUNCS.get(name)
    if fn is None:
        raise ValueError(f"Unknown easing '{name}'. Expected one of {sorted(EASING_FUNCS)}")
    return fn(t)


def ping_pong(t: float, hold: float = 0.12, asym: float = 0.5) -> float:
    """Smooth 0 -> 1 -> 0 cycle over t in [0, 1] with optional asymmetry."""
    t = t % 1.0
    if t < asym:
        u = t / asym
    else:
        u = 1.0 - (t - asym) / (1.0 - asym)
    if u <= hold:
        return 0.0
    if u >= 1.0 - hold:
        return 1.0
    return ease_in_out((u - hold) / (1.0 - 2.0 * hold))


# --- Front-view foreshortening, quad topology & smooth ramps (domain-agnostic 2D geometry) ---


def solve_ik_2bone_foreshortened(
    root: Vec2,
    target: Vec2,
    l1: float,
    l2: float,
    *,
    foreshorten: float = 0.0,
    bend_sign: int = 1,
    bias_x: float = 0.0,
) -> tuple[Vec2, Vec2]:
    """Blend analytical 2-bone IK with front-view orthographic foreshortening.

    When ``foreshorten == 0.0`` this matches :func:`solve_ik_2bone` exactly.
    As ``foreshorten`` approaches ``1.0``, the middle joint glides toward the
    direct ``root -> target`` axis (with optional lateral ``bias_x``) so a knee
    or elbow pointing toward the camera compresses naturally without bowing
    sideways.
    """
    knee_ik, end = solve_ik_2bone(root, target, l1, l2, bend_sign=bend_sign)
    w = max(0.0, min(1.0, float(foreshorten)))
    if w <= 0.0:
        return knee_ik, end
    ratio = l1 / max(1e-9, l1 + l2)
    knee_fwd: Vec2 = (
        lerp(root[0], end[0], ratio) + float(bias_x),
        lerp(root[1], end[1], ratio),
    )
    return lerp2(knee_ik, knee_fwd, w), end


def smooth_ramp(value: float, start: float, end: float) -> float:
    """Clamped linear ramp in ``[0, 1]`` from ``start`` to ``end``.

    Supports both rising (``start < end``) and falling (``start > end``) ranges.
    Returns ``1.0`` when ``value`` is past ``end`` and ``0.0`` before ``start``.
    """
    if math.isclose(start, end, abs_tol=1e-12):
        return 1.0 if value >= end else 0.0
    u = (float(value) - float(start)) / (float(end) - float(start))
    return max(0.0, min(1.0, u))


def quad_winding_sign(p0: Vec2, p1: Vec2, p2: Vec2, p3: Vec2) -> float:
    """Return signed double-area of quad ``(p0, p1, p2, p3)`` (shoelace formula).

    In SVG coordinates (y-down), positive values indicate clockwise winding and
    negative values indicate counter-clockwise winding. Zero indicates a
    degenerate or bowtie quad of equal opposite areas.
    """
    pts = (p0, p1, p2, p3)
    area2 = 0.0
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        area2 += x1 * y2 - x2 * y1
    return area2


def _segments_properly_intersect(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> bool:
    """Return True if open line segments ``(a, b)`` and ``(c, d)`` strictly cross."""
    def _cross(o: Vec2, p: Vec2, q: Vec2) -> float:
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    d1 = _cross(c, d, a)
    d2 = _cross(c, d, b)
    d3 = _cross(a, b, c)
    d4 = _cross(a, b, d)
    eps = 1e-9
    return ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and (
        (d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)
    )


def is_quad_self_intersecting(p0: Vec2, p1: Vec2, p2: Vec2, p3: Vec2) -> bool:
    """Return True if opposite edges of quad ``(p0, p1, p2, p3)`` cross (bowtie/hourglass)."""
    return _segments_properly_intersect(p0, p1, p2, p3) or _segments_properly_intersect(
        p1, p2, p3, p0
    )


# --- Locked-reach root solving, smooth lead-lag phases & stepping arcs ---


def solve_root_y_for_reach(
    root_x: float,
    target: Vec2,
    total_length: float,
    *,
    up_sign: float = -1.0,
    min_dy: float = 0.0,
) -> float:
    """Solve root vertical coordinate so ``dist((root_x, root_y), target) == total_length``.

    Useful for keeping a planted straight limb taut with zero slack while a root
    translates laterally (e.g., hip/pelvis height driven by an extended stance leg).
    When horizontal span exceeds ``total_length``, vertical offset clamps to ``min_dy``.
    ``up_sign=-1.0`` selects the higher point in SVG y-down coordinates.
    """
    if total_length < 0.0:
        raise ValueError("total_length must be non-negative")
    dx = abs(float(target[0]) - float(root_x))
    rem_sq = total_length * total_length - dx * dx
    dy = math.sqrt(rem_sq) if rem_sq > 0.0 else 0.0
    dy = max(float(min_dy), dy)
    direction = -1.0 if up_sign < 0.0 else 1.0
    return float(target[1]) + direction * dy


def lead_lag(p: float, *, power: float = 2.0) -> tuple[float, float]:
    """Return a C1-smooth staggered ``(lead, lag)`` pair for progress ``p`` in ``[0, 1]``.

    ``lead = 1 - (1 - u)^power`` advances ahead of ``lag = u^power`` with zero
    piecewise hitches, matching both endpoints ``(0, 0)`` and ``(1, 1)``.
    Useful for continuous overlapping actions (step before drop, reach before pull).
    """
    if power < 1.0:
        raise ValueError("power must be >= 1.0")
    u = max(0.0, min(1.0, float(p)))
    lead = 1.0 - (1.0 - u) ** power
    lag = u**power
    return lead, lag


def arc_lerp2(
    start: Vec2,
    end: Vec2,
    t: float,
    *,
    height: float = 0.0,
    up_sign: float = -1.0,
) -> Vec2:
    """Interpolate from ``start`` to ``end`` with a smooth sinusoidal vertical lift.

    Adds ``height * sin(pi * u)`` along the vertical axis (``up_sign=-1.0`` lifts
    upward in SVG y-down coordinates), keeping both endpoints pinned at ``u=0`` and ``u=1``.
    """
    u = max(0.0, min(1.0, float(t)))
    base = lerp2(start, end, u)
    direction = -1.0 if up_sign < 0.0 else 1.0
    lift = float(height) * math.sin(math.pi * u)
    return (base[0], base[1] + direction * lift)


def flush_cap_offset(limb_stroke_w: float, body_stroke_w: float = 0.0) -> float:
    """Return the offset needed so a round-capped limb stroke sits flush with a body edge.

    Equals ``max(0.0, 0.5 * (limb_stroke_w - body_stroke_w))`` — the exact distance a
    round endcap of width ``limb_stroke_w`` protrudes beyond a body stroke of width ``body_stroke_w``.
    """
    return max(0.0, 0.5 * (float(limb_stroke_w) - float(body_stroke_w)))


def ease_accelerate(t: float, *, power: float = 1.35) -> float:
    """Accelerating ease curve ``u^power`` that builds velocity into ``t=1``.

    Useful for explosive takeoff / push-off phases leading into a jump or launch.
    """
    if power < 1.0:
        raise ValueError("power must be >= 1.0")
    u = max(0.0, min(1.0, float(t)))
    return u**power


def ease_fast_out(t: float, *, power: float = 1.5) -> float:
    """Decelerating projectile ease curve ``1 - (1 - u)^power`` with max velocity at ``t=0``.

    Eliminates the mid-air stall caused by ``ease_in_out`` right after takeoff.
    """
    if power < 1.0:
        raise ValueError("power must be >= 1.0")
    u = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - u) ** power


def step_off_edge(
    start: Vec2,
    end: Vec2,
    t: float,
    *,
    edge_x: float,
    clear_margin: float = 10.0,
    lift_height: float = 4.0,
    clear_fraction: float = 0.55,
    up_sign: float = -1.0,
) -> Vec2:
    """Move from ``start`` to ``end`` by clearing horizontally past ``edge_x`` before dropping.

    Prevents an end effector from clipping diagonally through the top corner of a box or
    ledge. Clears toward the side of ``edge_x`` containing ``end[0]`` while staying above
    ``start[1]`` during the horizontal clearance phase, then drops smoothly to ``end``.
    """
    if not (0.0 < clear_fraction < 1.0):
        raise ValueError("clear_fraction must be strictly between 0 and 1")
    u = max(0.0, min(1.0, float(t)))
    sign_x = -1.0 if end[0] < edge_x else 1.0
    clear_x = float(edge_x) + sign_x * abs(float(clear_margin))
    direction_y = -1.0 if up_sign < 0.0 else 1.0
    if u < clear_fraction:
        s = u / clear_fraction
        x = lerp(start[0], clear_x, s)
        y = start[1] + direction_y * float(lift_height) * math.sin(math.pi * s)
        return (x, y)
    s = (u - clear_fraction) / (1.0 - clear_fraction)
    return (lerp(clear_x, end[0], s), lerp(start[1], end[1], s))
