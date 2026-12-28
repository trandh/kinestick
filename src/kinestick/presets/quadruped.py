"""Optional planar quadruped preset driven by normative canine kinematics & Hildebrand gaits.

Pure stdlib only. Models real quadruped limb anatomy for right-facing side view:
- Forelimb: backward-angled upper arm (elbow points back) + lower forearm.
- Hindlimb: 3-segment Z-leg (thigh forward -> stifle -> shin back -> hock -> metatarsus down).
Uses 60% stance / 40% swing timing and declarative `floor_pin` grounding.
"""

from __future__ import annotations

from typing import Any

from ..kinematics import Vec2
from ..rig import Bone, Rig, Track

# Hildebrand gait lag fractions for (rear_near, rear_far, front_near, front_far).
GAIT_DIAGRAMS: dict[str, tuple[float, float, float, float]] = {
    "walk": (0.0, 0.5, 0.25, 0.75),
    "trot": (0.0, 0.5, 0.5, 0.0),
}

_CYCLE_TS: tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.75, 0.9, 1.0)

# Normative canine sagittal-plane world angles (deg, right-facing: 0=+x, 90=+y).
# 0.0 = paw strike, 0.0..0.6 = stance, 0.6..1.0 = swing.
_FORE_UPPER_WORLD: tuple[float, ...] = (72.0, 96.0, 114.0, 128.0, 108.0, 82.0, 72.0)
_FORE_LOWER_LOCAL: tuple[float, ...] = (12.0, -8.0, -24.0, -22.0, 26.0, 8.0, 12.0)

_HIND_THIGH_WORLD: tuple[float, ...] = (64.0, 82.0, 98.0, 116.0, 92.0, 70.0, 64.0)
_HIND_SHIN_LOCAL: tuple[float, ...] = (52.0, 46.0, 38.0, 28.0, 66.0, 56.0, 52.0)
_HIND_META_LOCAL: tuple[float, ...] = (-34.0, -38.0, -40.0, -34.0, -68.0, -42.0, -34.0)


def _sample_periodic(vals: tuple[float, ...], u: float) -> float:
    x = u % 1.0
    for i in range(len(_CYCLE_TS) - 1):
        t0, t1 = _CYCLE_TS[i], _CYCLE_TS[i + 1]
        if t0 <= x <= t1:
            frac = (x - t0) / (t1 - t0)
            return vals[i] + (vals[i + 1] - vals[i]) * frac
    return vals[0]


def _shifted_angle_kfs(vals: tuple[float, ...], lag: float) -> tuple[dict[str, Any], ...]:
    return tuple(
        {"t": t, "angle": round(_sample_periodic(vals, t + lag), 1), "easing": "spline"}
        for t in _CYCLE_TS
    )


def build_quadruped_bones(
    *,
    hip_origin: Vec2 = (92.0, 86.0),
    spine_len: float = 54.0,
) -> list[Bone]:
    """Build a side-view quadruped skeleton with accurate fore/hind Z-joint geometry."""
    bones: list[Bone] = [
        Bone(
            id="pelvis",
            length=spine_len,
            origin=hip_origin,
            angle=-2.0,
            layer=0,
            shape={"type": "capsule", "width": 13.0, "pad": 4.0, "role": "fg"},
        ),
        Bone(
            id="tail",
            parent="pelvis",
            parent_attach="origin",
            length=19.0,
            angle=-142.0,
            layer=-1,
            shape={"type": "tapered", "w0": 4.2, "w1": 1.8, "role": "dim"},
        ),
        Bone(
            id="head",
            parent="pelvis",
            parent_attach="tip",
            length=16.0,
            angle=-28.0,
            layer=2,
            shape={
                "type": "group",
                "children": [
                    {"type": "capsule", "width": 7.5, "pad": 2.0, "role": "fg"},
                    {"type": "circle", "cx": 15.0, "cy": -2.0, "r": 5.5, "role": "fg"},
                    {"type": "polygon", "points": [[17, -2], [26, 0], [17, 3]], "role": "accent"},
                ],
            },
        ),
    ]

    for name, layer, role in (("front_far", -2, "dim"), ("front_near", 3, "fg")):
        bones.extend(
            [
                Bone(
                    id=f"{name}_upper",
                    parent="pelvis",
                    parent_attach="tip",
                    length=22.0,
                    angle=96.0,
                    layer=layer,
                    shape={"type": "tapered", "w0": 7.2, "w1": 5.0, "role": role},
                ),
                Bone(
                    id=f"{name}_lower",
                    parent=f"{name}_upper",
                    length=24.0,
                    angle=-8.0,
                    angle_space="local",
                    layer=layer,
                    shape={"type": "tapered", "w0": 4.8, "w1": 3.2, "role": role},
                ),
            ]
        )

    for name, layer, role in (("rear_far", -3, "dim"), ("rear_near", 2, "fg")):
        bones.extend(
            [
                Bone(
                    id=f"{name}_thigh",
                    parent="pelvis",
                    parent_attach="origin",
                    length=20.0,
                    angle=82.0,
                    layer=layer,
                    shape={"type": "tapered", "w0": 8.6, "w1": 5.8, "role": role},
                ),
                Bone(
                    id=f"{name}_shin",
                    parent=f"{name}_thigh",
                    length=18.0,
                    angle=46.0,
                    angle_space="local",
                    layer=layer,
                    shape={"type": "tapered", "w0": 5.4, "w1": 3.8, "role": role},
                ),
                Bone(
                    id=f"{name}_meta",
                    parent=f"{name}_shin",
                    length=15.0,
                    angle=-38.0,
                    angle_space="local",
                    layer=layer,
                    shape={"type": "tapered", "w0": 3.6, "w1": 2.8, "role": role},
                ),
            ]
        )
    return bones


def build_quadruped_rig(
    *,
    name: str = "Quadruped Walk",
    gait: str = "walk",
    dur: float = 1.6,
    floor_y: float = 136.0,
) -> Rig:
    """Create a grounded quadruped Rig using canine limb kinematics and Hildebrand timing."""
    if gait not in GAIT_DIAGRAMS:
        raise ValueError(f"Unknown gait '{gait}'. Expected one of {sorted(GAIT_DIAGRAMS)}")
    r_near, r_far, f_near, f_far = GAIT_DIAGRAMS[gait]
    tracks: list[Track] = [
        Track(
            type="fk",
            bone="pelvis",
            target="angle",
            keyframes=(
                {"t": 0.0, "angle": -2.0, "easing": "spline"},
                {"t": 0.25, "angle": 0.5, "easing": "spline"},
                {"t": 0.5, "angle": -2.0, "easing": "spline"},
                {"t": 0.75, "angle": 0.5, "easing": "spline"},
                {"t": 1.0, "angle": -2.0, "easing": "spline"},
            ),
        ),
        Track(
            type="fk",
            bone="tail",
            keyframes=(
                {"t": 0.0, "angle": -142.0, "easing": "spline"},
                {"t": 0.5, "angle": -128.0, "easing": "spline"},
                {"t": 1.0, "angle": -142.0, "easing": "spline"},
            ),
        ),
        Track(
            type="fk",
            bone="head",
            angle_space="world",
            keyframes=(
                {"t": 0.0, "angle": -26.0, "easing": "spline"},
                {"t": 0.5, "angle": -22.0, "easing": "spline"},
                {"t": 1.0, "angle": -26.0, "easing": "spline"},
            ),
        ),
    ]

    for name_f, lag in (("front_near", f_near), ("front_far", f_far)):
        tracks.append(
            Track(
                type="fk",
                bone=f"{name_f}_upper",
                angle_space="world",
                keyframes=_shifted_angle_kfs(_FORE_UPPER_WORLD, lag),
            )
        )
        tracks.append(
            Track(
                type="fk",
                bone=f"{name_f}_lower",
                angle_space="local",
                keyframes=_shifted_angle_kfs(_FORE_LOWER_LOCAL, lag),
            )
        )

    for name_r, lag in (("rear_near", r_near), ("rear_far", r_far)):
        tracks.append(
            Track(
                type="fk",
                bone=f"{name_r}_thigh",
                angle_space="world",
                keyframes=_shifted_angle_kfs(_HIND_THIGH_WORLD, lag),
            )
        )
        tracks.append(
            Track(
                type="fk",
                bone=f"{name_r}_shin",
                angle_space="local",
                keyframes=_shifted_angle_kfs(_HIND_SHIN_LOCAL, lag),
            )
        )
        tracks.append(
            Track(
                type="fk",
                bone=f"{name_r}_meta",
                angle_space="local",
                keyframes=_shifted_angle_kfs(_HIND_META_LOCAL, lag),
            )
        )

    tracks.append(
        Track(
            type="floor_pin",
            bone="pelvis",
            contact_bones=(
                "front_near_lower",
                "front_far_lower",
                "rear_near_meta",
                "rear_far_meta",
            ),
            clearance=0.4,
        )
    )

    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=12,
        static_t=0.25,
        floor_y=floor_y,
        shadow={"cx": 119.0, "y": floor_y, "rx": 36.0, "ry": 3.0, "opacity": 0.48},
        bones=tuple(build_quadruped_bones()),
        tracks=tuple(tracks),
    )
