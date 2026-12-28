"""Arbitrary bone-tree rig model, keyframe tracks, props, and deterministic evaluation.

Pure stdlib only. Zero domain-specific or humanoid assumptions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .kinematics import (
    Vec2,
    apply_easing,
    bone_angle_deg,
    dist,
    fk,
    lerp,
    lerp2,
    solve_fabrik,
    solve_ik_2bone,
    wrap_angle_deg,
)
from .shapes import effector_tip_offset, shape_bottom_offset

DEFAULT_STYLE: dict[str, str] = {
    "bg": "#14181F",
    "fg": "#EAECEF",
    "dim": "#7C8594",
    "accent": "#3B82F6",
    "muted": "#3A4252",
    "floor": "#2E3543",
}

THEMES: dict[str, dict[str, str]] = {
    "dark": dict(DEFAULT_STYLE),
    "light": {
        "bg": "#F8FAFC",
        "fg": "#0F172A",
        "dim": "#64748B",
        "accent": "#2563EB",
        "muted": "#CBD5E1",
        "floor": "#94A3B8",
    },
    "blueprint": {
        "bg": "#0B2545",
        "fg": "#E6F1FF",
        "dim": "#6FA3D6",
        "accent": "#38BDF8",
        "muted": "#1B426F",
        "floor": "#4B86B4",
    },
    "paper": {
        "bg": "#FAF6EE",
        "fg": "#292524",
        "dim": "#78716C",
        "accent": "#D97706",
        "muted": "#E7E0D3",
        "floor": "#A8A29E",
    },
}


def apply_theme(rig: Rig, theme: str) -> Rig:
    """Return a copy of `rig` with its style palette replaced by a named theme."""
    if theme not in THEMES:
        raise ValueError(f"Unknown theme '{theme}'. Expected one of {sorted(THEMES)}")
    return Rig(
        name=rig.name,
        description=rig.description,
        viewbox=rig.viewbox,
        dur=rig.dur,
        samples=rig.samples,
        static_t=rig.static_t,
        floor_y=rig.floor_y,
        floor_x=rig.floor_x,
        shadow=rig.shadow,
        style=dict(THEMES[theme]),
        bones=rig.bones,
        props=rig.props,
        tracks=rig.tracks,
    )


@dataclass(frozen=True)
class Bone:
    """Single rigid bone segment authored in local (0, 0) -> (length, 0) space."""

    id: str
    length: float
    parent: str | None = None
    origin: Vec2 = (0.0, 0.0)
    angle: float = 0.0
    angle_space: str = "world"  # "world" | "local"
    angle_limits: tuple[float, float] | None = (
        None  # optional [min_deg, max_deg] relative to parent
    )
    layer: int = 0
    shape: dict[str, Any] | None = None
    end_effector: dict[str, Any] | None = None
    flip_y: bool = False
    clip_floor: bool = False
    halo: float = 0.0  # > 0 emits a background-colored separation outline behind the bone
    parent_attach: str = "tip"  # "tip" | "origin"


@dataclass(frozen=True)
class Prop:
    """Rigid scene prop that can sit in world space or attach to a bone tip."""

    id: str
    shape: dict[str, Any]
    pos: Vec2 = (0.0, 0.0)
    angle: float = 0.0
    layer: int = 5
    length: float = 0.0


@dataclass(frozen=True)
class Track:
    """Keyframe animation track targeting a bone, chain, end effector, or prop."""

    type: str  # "fk" | "ik_2bone" | "fabrik" | "effector_state" | "prop_attach" | "floor_pin"
    keyframes: tuple[dict[str, Any], ...] = ()
    bone: str | None = None
    bones: tuple[str, ...] = ()
    prop: str | None = None
    # For fk: "angle" (default) or "origin"
    target: str | None = None
    angle_space: str | None = None  # Optional override: "world" | "local"
    bend_sign: int = 1
    soft_limit: float = 0.985
    anchor_root: bool = True
    tol: float = 0.05
    max_iter: int = 12
    respect_limits: bool = False
    contact_bones: tuple[str, ...] = ()
    clearance: float = 0.5


@dataclass(frozen=True)
class EndEffectorState:
    """Evaluated end-effector state for a bone at a single sample time."""

    state: str
    open_angle_deg: float


@dataclass
class EvaluatedFrame:
    """World-space pose of every bone, end effector, and prop at normalized time t."""

    t: float
    bone_pos: dict[str, Vec2] = field(default_factory=dict)
    bone_angle: dict[str, float] = field(default_factory=dict)
    bone_end: dict[str, Vec2] = field(default_factory=dict)
    effector_states: dict[str, EndEffectorState] = field(default_factory=dict)
    prop_pos: dict[str, Vec2] = field(default_factory=dict)
    prop_angle: dict[str, float] = field(default_factory=dict)
    ik_shortfalls: list[dict[str, Any]] = field(default_factory=list)
    shadow_state: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Rig:
    """Complete declarative 2D articulated rig."""

    name: str
    viewbox: tuple[float, float, float, float] = (0.0, 0.0, 240.0, 160.0)
    dur: float = 2.4
    samples: int = 24
    static_t: float = 0.5
    floor_y: float | None = 136.0
    floor_x: tuple[float, float] = (16.0, 224.0)
    shadow: dict[str, Any] | None = None
    style: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_STYLE))
    bones: tuple[Bone, ...] = ()
    props: tuple[Prop, ...] = ()
    tracks: tuple[Track, ...] = ()
    description: str = ""

    def bone_map(self) -> dict[str, Bone]:
        return {b.id: b for b in self.bones}

    def topo_order(self) -> list[Bone]:
        """Return bones in deterministic parent-before-child topological order."""
        by_id = self.bone_map()
        visited: set[str] = set()
        visiting: set[str] = set()
        order: list[Bone] = []

        def visit(bid: str) -> None:
            if bid in visited:
                return
            if bid in visiting:
                raise ValueError(f"Cycle detected in bone hierarchy involving '{bid}'")
            if bid not in by_id:
                raise ValueError(f"Missing parent bone reference '{bid}'")
            visiting.add(bid)
            bone = by_id[bid]
            if bone.parent is not None:
                visit(bone.parent)
            visiting.remove(bid)
            visited.add(bid)
            order.append(bone)

        for b in self.bones:
            visit(b.id)
        return order


def _catmull_rom(p0: float, p1: float, p2: float, p3: float, u: float) -> float:
    """Evaluate a uniform Catmull-Rom spline segment between p1 and p2 at u in [0, 1]."""
    u2 = u * u
    u3 = u2 * u
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * u
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u3
    )


def _interpolate_scalar_kf(kfs: tuple[dict[str, Any], ...], field_name: str, t: float) -> float:
    if not kfs:
        return 0.0
    if t <= float(kfs[0]["t"]):
        return float(kfs[0][field_name])
    if t >= float(kfs[-1]["t"]):
        return float(kfs[-1][field_name])
    n = len(kfs)
    for i in range(n - 1):
        a, b = kfs[i], kfs[i + 1]
        ta, tb = float(a["t"]), float(b["t"])
        if ta <= t <= tb:
            span = tb - ta
            u = 0.0 if span < 1e-9 else (t - ta) / span
            easing = str(b.get("easing", a.get("easing", "linear")))
            if easing == "spline" and n >= 3:
                p0 = float(kfs[max(0, i - 1)][field_name])
                p1 = float(a[field_name])
                p2 = float(b[field_name])
                p3 = float(kfs[min(n - 1, i + 2)][field_name])
                return _catmull_rom(p0, p1, p2, p3, u)
            u = apply_easing(easing, u)
            return lerp(float(a[field_name]), float(b[field_name]), u)
    return float(kfs[-1][field_name])


def _interpolate_vec2_kf(kfs: tuple[dict[str, Any], ...], field_name: str, t: float) -> Vec2:
    if not kfs:
        return (0.0, 0.0)
    if t <= float(kfs[0]["t"]):
        p = kfs[0][field_name]
        return (float(p[0]), float(p[1]))
    if t >= float(kfs[-1]["t"]):
        p = kfs[-1][field_name]
        return (float(p[0]), float(p[1]))
    n = len(kfs)
    for i in range(n - 1):
        a, b = kfs[i], kfs[i + 1]
        ta, tb = float(a["t"]), float(b["t"])
        if ta <= t <= tb:
            span = tb - ta
            u = 0.0 if span < 1e-9 else (t - ta) / span
            easing = str(b.get("easing", a.get("easing", "linear")))
            if easing == "spline" and n >= 3:
                pa0 = kfs[max(0, i - 1)][field_name]
                pa1 = a[field_name]
                pa2 = b[field_name]
                pa3 = kfs[min(n - 1, i + 2)][field_name]
                return (
                    _catmull_rom(float(pa0[0]), float(pa1[0]), float(pa2[0]), float(pa3[0]), u),
                    _catmull_rom(float(pa0[1]), float(pa1[1]), float(pa2[1]), float(pa3[1]), u),
                )
            u = apply_easing(easing, u)
            pa, pb = a[field_name], b[field_name]
            return lerp2((float(pa[0]), float(pa[1])), (float(pb[0]), float(pb[1])), u)
    p = kfs[-1][field_name]
    return (float(p[0]), float(p[1]))


def _eval_effector_kf(
    effector: dict[str, Any],
    kfs: tuple[dict[str, Any], ...],
    t: float,
) -> EndEffectorState:
    base_state = str(effector.get("type", "open"))
    base_angle = float(effector.get("open_angle_deg", 28.0))
    if not kfs:
        return EndEffectorState(state=base_state, open_angle_deg=base_angle)

    # State is stepped (latest keyframe with kf.t <= t).
    state = base_state
    for kf in kfs:
        if float(kf["t"]) <= t + 1e-9 and "state" in kf:
            state = str(kf["state"])

    # Open angle interpolates smoothly across keyframes that define it.
    angle_kfs = tuple(kf for kf in kfs if "open_angle_deg" in kf)
    if angle_kfs:
        angle = _interpolate_scalar_kf(angle_kfs, "open_angle_deg", t)
    else:
        angle = base_angle
    return EndEffectorState(state=state, open_angle_deg=angle)


def _solve_fk_pass(
    order: list[Bone],
    origin_overrides: dict[str, Vec2],
    angle_overrides: dict[str, float],
    angle_space_overrides: dict[str, str] | None = None,
) -> tuple[dict[str, Vec2], dict[str, float], dict[str, Vec2]]:
    pos: dict[str, Vec2] = {}
    ang: dict[str, float] = {}
    end: dict[str, Vec2] = {}
    spaces = angle_space_overrides or {}
    for bone in order:
        if bone.parent is None:
            p0 = origin_overrides.get(bone.id, bone.origin)
            parent_ang = 0.0
        else:
            anchor = pos[bone.parent] if bone.parent_attach == "origin" else end[bone.parent]
            p0 = (anchor[0] + bone.origin[0], anchor[1] + bone.origin[1])
            parent_ang = ang[bone.parent]
        raw_a = angle_overrides.get(bone.id, bone.angle)
        space = spaces.get(bone.id, bone.angle_space)
        a = parent_ang + raw_a if (space == "local" and bone.parent is not None) else raw_a
        p1 = fk(p0, bone.length, a)
        pos[bone.id] = p0
        ang[bone.id] = a
        end[bone.id] = p1
    return pos, ang, end


def evaluate_rig(rig: Rig, t: float) -> EvaluatedFrame:
    """Evaluate bone transforms, IK chains, effectors, and props at normalized time t in [0, 1]."""
    t = max(0.0, min(1.0, float(t)))
    order = rig.topo_order()
    by_id = rig.bone_map()

    origin_overrides: dict[str, Vec2] = {}
    angle_overrides: dict[str, float] = {}
    angle_space_overrides: dict[str, str] = {}
    effector_states: dict[str, EndEffectorState] = {
        b.id: EndEffectorState(
            state=str(b.end_effector.get("type", "open")),
            open_angle_deg=float(b.end_effector.get("open_angle_deg", 28.0)),
        )
        for b in order
        if b.end_effector is not None
    }

    # 1. Apply FK and effector_state tracks.
    for track in rig.tracks:
        if track.type == "fk" and track.bone is not None:
            if track.target == "origin":
                origin_overrides[track.bone] = _interpolate_vec2_kf(track.keyframes, "pos", t)
            else:
                angle_overrides[track.bone] = _interpolate_scalar_kf(track.keyframes, "angle", t)
                if track.angle_space is not None:
                    angle_space_overrides[track.bone] = track.angle_space
        elif track.type == "effector_state" and track.bone is not None:
            bone = by_id[track.bone]
            if bone.end_effector is not None:
                effector_states[track.bone] = _eval_effector_kf(
                    bone.end_effector, track.keyframes, t
                )

    # 2. Initial FK pass establishes chain roots and seed poses for IK/FABRIK.
    pos, ang, end = _solve_fk_pass(order, origin_overrides, angle_overrides, angle_space_overrides)

    # 3. Apply IK and FABRIK tracks, updating downstream angle overrides.
    ik_shortfalls: list[dict[str, Any]] = []
    for track in rig.tracks:
        if track.type == "ik_2bone" and len(track.bones) == 2:
            b1_id, b2_id = track.bones
            b1, b2 = by_id[b1_id], by_id[b2_id]
            root = pos[b1_id]
            target = _interpolate_vec2_kf(track.keyframes, "target", t)
            max_reach = b1.length + b2.length
            d_target = dist(root, target)
            if d_target > max_reach + 0.05:
                ik_shortfalls.append(
                    {
                        "bone": b2_id,
                        "t": round(t, 4),
                        "reach": round(max_reach, 2),
                        "distance": round(d_target, 2),
                        "shortfall": round(d_target - max_reach, 2),
                    }
                )
            joint, tip = solve_ik_2bone(
                root,
                target,
                b1.length,
                b2.length,
                bend_sign=track.bend_sign,
                soft_limit=track.soft_limit,
            )
            angle_overrides[b1_id] = bone_angle_deg(root, joint)
            angle_overrides[b2_id] = bone_angle_deg(joint, tip)
            angle_space_overrides[b1_id] = "world"
            angle_space_overrides[b2_id] = "world"
            # Re-run FK so children attached to this chain follow immediately.
            pos, ang, end = _solve_fk_pass(
                order, origin_overrides, angle_overrides, angle_space_overrides
            )

        elif track.type == "fabrik" and len(track.bones) >= 2:
            chain = [by_id[bid] for bid in track.bones]
            seed_pts: list[Vec2] = [pos[chain[0].id]] + [end[b.id] for b in chain]
            lengths = [b.length for b in chain]
            target = _interpolate_vec2_kf(track.keyframes, "target", t)
            max_reach = sum(lengths)
            d_target = dist(seed_pts[0], target)
            if track.anchor_root and d_target > max_reach + 0.05:
                ik_shortfalls.append(
                    {
                        "bone": chain[-1].id,
                        "t": round(t, 4),
                        "reach": round(max_reach, 2),
                        "distance": round(d_target, 2),
                        "shortfall": round(d_target - max_reach, 2),
                    }
                )
            solved = solve_fabrik(
                seed_pts,
                lengths,
                target,
                anchor_root=track.anchor_root,
                tol=track.tol,
                max_iter=track.max_iter,
            )
            if not track.anchor_root:
                origin_overrides[chain[0].id] = solved[0]
            clamped_world: dict[str, float] = {}
            for i, b in enumerate(chain):
                solved_ang = bone_angle_deg(solved[i], solved[i + 1])
                if track.respect_limits and b.angle_limits is not None:
                    if b.parent is not None and b.parent in clamped_world:
                        parent_ang = clamped_world[b.parent]
                    elif b.parent is not None and b.parent in ang:
                        parent_ang = ang[b.parent]
                    elif i > 0:
                        parent_ang = bone_angle_deg(solved[i - 1], solved[i])
                    else:
                        parent_ang = 0.0
                    rel = wrap_angle_deg(solved_ang - parent_ang)
                    clamped = max(b.angle_limits[0], min(b.angle_limits[1], rel))
                    solved_ang = parent_ang + clamped
                clamped_world[b.id] = solved_ang
                angle_overrides[b.id] = solved_ang
                angle_space_overrides[b.id] = "world"
            pos, ang, end = _solve_fk_pass(
                order, origin_overrides, angle_overrides, angle_space_overrides
            )

    # 3b. Optional declarative floor_pin tracks: shift root bone y so contact bones rest on floor_y.
    if rig.floor_y is not None:
        for track in rig.tracks:
            if track.type != "floor_pin" or track.bone is None or not track.contact_bones:
                continue
            lowest_y = -1e9
            for cid in track.contact_bones:
                if cid not in by_id:
                    continue
                cb = by_id[cid]
                r_p, r_d = shape_bottom_offset(cb.shape)
                lowest_y = max(lowest_y, pos[cid][1] + r_p, end[cid][1] + r_d)
            if lowest_y > -1e8:
                shift_y = (rig.floor_y - track.clearance) - lowest_y
                root_id = track.bone
                rx, ry = origin_overrides.get(root_id, by_id[root_id].origin)
                origin_overrides[root_id] = (rx, ry + shift_y)
                pos, ang, end = _solve_fk_pass(
                    order, origin_overrides, angle_overrides, angle_space_overrides
                )

    # 4. Evaluate props (static or attached/released via prop_attach tracks).
    prop_pos: dict[str, Vec2] = {p.id: p.pos for p in rig.props}
    prop_angle: dict[str, float] = {p.id: p.angle for p in rig.props}
    for track in rig.tracks:
        if track.type != "prop_attach" or track.prop is None:
            continue
        kfs = track.keyframes
        if not kfs:
            continue
        active_kf = kfs[0]
        for kf in kfs:
            if float(kf["t"]) <= t + 1e-9:
                active_kf = kf
        if active_kf.get("attached") and active_kf.get("bone") in by_id:
            bid = str(active_kf["bone"])
            bone = by_id[bid]
            tip = end[bid]
            b_ang = ang[bid]
            eff_state = effector_states.get(bid)
            eff_off = (
                effector_tip_offset(bone.end_effector, eff_state.state if eff_state else None)
                if bone.end_effector
                else 0.0
            )
            raw_off = active_kf.get("offset", [0.0, 0.0])
            lx = eff_off + float(raw_off[0])
            ly = float(raw_off[1])
            rad = math.radians(b_ang)
            ca, sa = math.cos(rad), math.sin(rad)
            prop_pos[track.prop] = (tip[0] + lx * ca - ly * sa, tip[1] + lx * sa + ly * ca)
            if active_kf.get("inherit_rotation", True):
                prop_angle[track.prop] = b_ang + float(active_kf.get("angle", 0.0))
            else:
                prop_angle[track.prop] = float(active_kf.get("angle", 0.0))
        elif "pos" in active_kf:
            p = active_kf["pos"]
            prop_pos[track.prop] = (float(p[0]), float(p[1]))
            if "angle" in active_kf:
                prop_angle[track.prop] = float(active_kf["angle"])

    shadow_state: dict[str, float] = {}
    if rig.shadow is not None:
        shadow_state = {
            "cx": float(rig.shadow.get("cx", (rig.viewbox[0] + rig.viewbox[2]) * 0.5)),
            "rx": float(rig.shadow.get("rx", 24.0)),
            "opacity": float(rig.shadow.get("opacity", 0.55)),
        }
        for track in rig.tracks:
            if track.type == "shadow" and track.keyframes:
                for key in ("cx", "rx", "opacity"):
                    kfs_k = tuple(kf for kf in track.keyframes if key in kf)
                    if kfs_k:
                        shadow_state[key] = _interpolate_scalar_kf(kfs_k, key, t)

    return EvaluatedFrame(
        t=t,
        bone_pos=pos,
        bone_angle=ang,
        bone_end=end,
        effector_states=effector_states,
        prop_pos=prop_pos,
        prop_angle=prop_angle,
        ik_shortfalls=ik_shortfalls,
        shadow_state=shadow_state,
    )
