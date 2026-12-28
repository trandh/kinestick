"""Optional planar robotics arm preset using truss beams, pivot bolts, and a claw gripper.

Pure stdlib only. Demonstrates non-human mechanical linkages built on the core engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..kinematics import Vec2
from ..rig import Bone, Rig, Track


def truss_link_shape(
    *,
    width: float = 10.0,
    bays: int = 3,
    role: str = "fg",
    strut_role: str = "dim",
    bolt_role: str = "accent",
    bolt_r: float = 2.2,
    stroke_width: float = 1.8,
) -> dict[str, Any]:
    """Build a reusable truss beam descriptor with pivot bolt circles."""
    return {
        "type": "truss",
        "width": width,
        "bays": bays,
        "role": role,
        "strut_role": strut_role,
        "bolt_role": bolt_role,
        "bolt_r": bolt_r,
        "stroke_width": stroke_width,
        "bolts": True,
        "diagonals": True,
    }


def pedestal_base_shape(
    width: float = 34.0, height: float = 10.0, role: str = "muted"
) -> dict[str, Any]:
    """Build a bolted mechanical mounting pedestal rooted at (0, 0)."""
    return {
        "type": "group",
        "children": [
            {
                "type": "rect",
                "x": -width * 0.5,
                "y": -height,
                "width": width,
                "height": height,
                "rx": 2.0,
                "role": role,
                "stroke_width": 1.6,
            },
            {"type": "circle", "cx": -width * 0.34, "cy": -height * 0.5, "r": 1.5, "role": "dim"},
            {"type": "circle", "cx": width * 0.34, "cy": -height * 0.5, "r": 1.5, "role": "dim"},
        ],
    }


def build_planar_arm_bones(
    *,
    base_origin: Vec2 = (72.0, 126.0),
    lengths: Sequence[float] = (46.0, 38.0, 22.0),
    initial_angles: Sequence[float] | None = None,
    include_base: bool = True,
    claw_open_angle_deg: float = 28.0,
) -> list[Bone]:
    """Build a planar N-link robotic arm using truss beams and a terminal claw gripper."""
    n = len(lengths)
    if n < 1:
        raise ValueError("build_planar_arm_bones requires at least 1 link length")
    angles = (
        list(initial_angles) if initial_angles is not None else [-65.0 + 30.0 * i for i in range(n)]
    )
    if len(angles) != n:
        raise ValueError(f"Expected {n} initial angles, got {len(angles)}")

    bones: list[Bone] = []
    if include_base:
        bones.append(
            Bone(
                id="base",
                length=0.0,
                origin=(base_origin[0], base_origin[1] + 10.0),
                angle=0.0,
                layer=0,
                shape=pedestal_base_shape(),
            )
        )

    for i, (seg_len, ang) in enumerate(zip(lengths, angles, strict=True)):
        is_last = i == n - 1
        width = max(6.0, 11.0 - i * 1.8)
        bays = max(2, int(round(seg_len / 14.0)))
        bones.append(
            Bone(
                id=f"link_{i + 1}",
                parent=None if i == 0 else f"link_{i}",
                origin=base_origin if i == 0 else (0.0, 0.0),
                length=float(seg_len),
                angle=float(ang),
                layer=i + 1,
                shape=truss_link_shape(
                    width=width,
                    bays=bays,
                    role="fg",
                    bolt_role="accent" if i < n - 1 else "fg",
                ),
                end_effector=(
                    {
                        "type": "claw",
                        "role": "accent",
                        "bolt_role": "fg",
                        "size": 0.95,
                        "open_angle_deg": claw_open_angle_deg,
                    }
                    if is_last
                    else None
                ),
            )
        )
    return bones


def build_planar_arm_rig(
    *,
    name: str = "Planar Robot Arm",
    base_origin: Vec2 = (72.0, 126.0),
    lengths: Sequence[float] = (46.0, 38.0, 22.0),
    tracks: list[Track] | None = None,
    dur: float = 4.0,
    floor_y: float = 136.0,
) -> Rig:
    """Create a ready-to-compile planar N-link robotic arm Rig."""
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=32,
        static_t=0.5,
        floor_y=floor_y,
        bones=tuple(build_planar_arm_bones(base_origin=base_origin, lengths=lengths)),
        tracks=tuple(tracks or []),
    )
