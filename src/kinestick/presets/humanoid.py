"""Optional side-view humanoid skeleton preset with neutral styling.

Pure stdlib only. Zero anatomical soft-tissue overlays or exercise catalogs.
Exposes 'open', 'flat', and 'grip' end-effector states on the hands, a 2-segment
foot + toe hinge for natural rolling gait, and overridable ROM defaults.
"""

from __future__ import annotations

from typing import Any

from ..kinematics import Vec2
from ..rig import Bone, Rig, Track

# Balanced ~7.5-head gender-neutral adult proportions (total height ~105.5px, head height 14px):
# leg (hip-to-floor) ~52% of height, foot ~1.0 head length, wrist slightly below hip.
DEFAULT_PROPORTIONS: dict[str, float] = {
    "torso": 33.0,
    "neck_head": 12.2,
    "head_r": 6.8,
    "upper_arm": 20.5,
    "forearm": 19.5,
    "thigh": 27.0,
    "shin": 26.0,
    "foot": 8.0,
    "toe": 4.5,
}

# Parent-relative default ROM limits in degrees for a right-facing side-view humanoid.
# Pass rom_overrides={bone_id: (min_deg, max_deg)} or rom_overrides={bone_id: None} to override
# or disable any joint limit (e.g., for stylized or hyper-flexible characters).
DEFAULT_HUMANOID_ROM: dict[str, tuple[float, float]] = {
    "shin": (-2.0, 140.0),
    "far_shin": (-2.0, 140.0),
    "foot": (-135.0, -45.0),
    "far_foot": (-135.0, -45.0),
    "toe": (-75.0, 20.0),
    "far_toe": (-75.0, 20.0),
    "forearm": (-145.0, 2.0),
    "far_forearm": (-145.0, 2.0),
}

HUMANOID_HAND_STATES: frozenset[str] = frozenset({"open", "flat", "grip"})


def _head_shape(neck_len: float, head_r: float, role: str = "fg") -> dict[str, Any]:
    return {
        "type": "group",
        "children": [
            {
                "type": "stroke",
                "x0": 0.0,
                "y0": 0.0,
                "x1": neck_len,
                "y1": 0.0,
                "width": 3.8,
                "role": role,
            },
            {"type": "circle", "cx": neck_len, "cy": 0.0, "r": head_r, "role": role},
        ],
    }


def _foot_shape(length: float, width: float, role: str = "fg") -> dict[str, Any]:
    """Heel-to-ball foot segment with a slight rear heel cap."""
    return {
        "type": "capsule",
        "width": width,
        "pad": 2.0,
        "role": role,
    }


def _resolve_rom(
    bone_id: str,
    use_default_rom: bool,
    rom_overrides: dict[str, tuple[float, float] | None] | None,
) -> tuple[float, float] | None:
    if rom_overrides and bone_id in rom_overrides:
        return rom_overrides[bone_id]
    if use_default_rom:
        return DEFAULT_HUMANOID_ROM.get(bone_id)
    return None


def build_side_humanoid_bones(
    *,
    hip_origin: Vec2 = (120.0, 86.0),
    hand_state: str = "open",
    far_hand_state: str | None = None,
    proportions: dict[str, float] | None = None,
    include_far_limbs: bool = True,
    include_toes: bool = True,
    use_default_rom: bool = True,
    rom_overrides: dict[str, tuple[float, float] | None] | None = None,
) -> list[Bone]:
    """Build a neutral 2.5D side-view humanoid bone tree rooted at `hip`."""
    if hand_state not in HUMANOID_HAND_STATES:
        raise ValueError(
            f"Unsupported hand_state '{hand_state}'. Expected one of {sorted(HUMANOID_HAND_STATES)}"
        )
    far_state = far_hand_state if far_hand_state is not None else hand_state
    if far_state not in HUMANOID_HAND_STATES:
        raise ValueError(
            f"Unsupported far_hand_state '{far_state}'. Expected one of {sorted(HUMANOID_HAND_STATES)}"
        )

    p = {**DEFAULT_PROPORTIONS, **(proportions or {})}
    bones: list[Bone] = []

    if include_far_limbs:
        bones.extend(
            [
                Bone(
                    id="far_thigh",
                    parent="hip",
                    parent_attach="origin",
                    length=p["thigh"],
                    angle=92.0,
                    layer=-3,
                    shape={"type": "tapered", "w0": 10.5, "w1": 7.5, "role": "dim"},
                ),
                Bone(
                    id="far_shin",
                    parent="far_thigh",
                    length=p["shin"],
                    angle=90.0,
                    angle_limits=_resolve_rom("far_shin", use_default_rom, rom_overrides),
                    layer=-3,
                    shape={"type": "tapered", "w0": 7.2, "w1": 4.8, "role": "dim"},
                ),
                Bone(
                    id="far_foot",
                    parent="far_shin",
                    length=p["foot"] if include_toes else p["foot"] + p["toe"],
                    angle=0.0,
                    angle_limits=_resolve_rom("far_foot", use_default_rom, rom_overrides),
                    layer=-3,
                    shape=_foot_shape(p["foot"], 3.2, role="dim"),
                ),
            ]
        )
        if include_toes:
            bones.append(
                Bone(
                    id="far_toe",
                    parent="far_foot",
                    length=p["toe"],
                    angle=0.0,
                    angle_limits=_resolve_rom("far_toe", use_default_rom, rom_overrides),
                    layer=-3,
                    shape={"type": "capsule", "width": 2.6, "pad": 1.2, "role": "dim"},
                )
            )
        bones.extend(
            [
                Bone(
                    id="far_upper_arm",
                    parent="hip",
                    parent_attach="tip",
                    length=p["upper_arm"],
                    angle=90.0,
                    layer=-2,
                    shape={"type": "tapered", "w0": 7.0, "w1": 5.2, "role": "dim"},
                ),
                Bone(
                    id="far_forearm",
                    parent="far_upper_arm",
                    length=p["forearm"],
                    angle=88.0,
                    angle_limits=_resolve_rom("far_forearm", use_default_rom, rom_overrides),
                    layer=-2,
                    shape={"type": "tapered", "w0": 5.2, "w1": 3.8, "role": "dim"},
                    end_effector={"type": far_state, "role": "dim", "size": 0.9},
                ),
            ]
        )

    bones.extend(
        [
            Bone(
                id="hip",
                length=p["torso"],
                origin=hip_origin,
                angle=-90.0,
                layer=0,
                shape={"type": "tapered", "w0": 11.5, "w1": 9.0, "role": "fg"},
            ),
            Bone(
                id="head",
                parent="hip",
                parent_attach="tip",
                length=p["neck_head"],
                angle=-90.0,
                layer=1,
                shape=_head_shape(p["neck_head"], p["head_r"], role="fg"),
            ),
            Bone(
                id="thigh",
                parent="hip",
                parent_attach="origin",
                length=p["thigh"],
                angle=90.0,
                layer=2,
                shape={"type": "tapered", "w0": 11.5, "w1": 8.0, "role": "fg"},
            ),
            Bone(
                id="shin",
                parent="thigh",
                length=p["shin"],
                angle=90.0,
                angle_limits=_resolve_rom("shin", use_default_rom, rom_overrides),
                layer=2,
                shape={"type": "tapered", "w0": 8.0, "w1": 5.2, "role": "fg"},
            ),
            Bone(
                id="foot",
                parent="shin",
                length=p["foot"] if include_toes else p["foot"] + p["toe"],
                angle=0.0,
                angle_limits=_resolve_rom("foot", use_default_rom, rom_overrides),
                layer=2,
                shape=_foot_shape(p["foot"], 3.4, role="fg"),
            ),
        ]
    )
    if include_toes:
        bones.append(
            Bone(
                id="toe",
                parent="foot",
                length=p["toe"],
                angle=0.0,
                angle_limits=_resolve_rom("toe", use_default_rom, rom_overrides),
                layer=2,
                shape={"type": "capsule", "width": 2.8, "pad": 1.3, "role": "fg"},
            )
        )
    bones.extend(
        [
            Bone(
                id="upper_arm",
                parent="hip",
                parent_attach="tip",
                length=p["upper_arm"],
                angle=86.0,
                layer=4,
                shape={"type": "tapered", "w0": 7.4, "w1": 5.6, "role": "fg"},
            ),
            Bone(
                id="forearm",
                parent="upper_arm",
                length=p["forearm"],
                angle=80.0,
                angle_limits=_resolve_rom("forearm", use_default_rom, rom_overrides),
                layer=4,
                shape={"type": "tapered", "w0": 5.6, "w1": 4.2, "role": "fg"},
                end_effector={"type": hand_state, "role": "fg", "size": 0.95},
            ),
        ]
    )
    return bones


def build_humanoid_rig(
    *,
    name: str = "Humanoid Rig",
    hip_origin: Vec2 = (120.0, 86.0),
    hand_state: str = "open",
    tracks: list[Track] | None = None,
    dur: float = 2.4,
    floor_y: float = 136.0,
    include_toes: bool = True,
    use_default_rom: bool = True,
    rom_overrides: dict[str, tuple[float, float] | None] | None = None,
    shadow: dict[str, Any] | None = None,
) -> Rig:
    """Create a ready-to-compile neutral side-view humanoid Rig."""
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=24,
        static_t=0.5,
        floor_y=floor_y,
        shadow=shadow,
        bones=tuple(
            build_side_humanoid_bones(
                hip_origin=hip_origin,
                hand_state=hand_state,
                include_toes=include_toes,
                use_default_rom=use_default_rom,
                rom_overrides=rom_overrides,
            )
        ),
        tracks=tuple(tracks or []),
    )


def build_front_humanoid_bones(
    *,
    hip_origin: Vec2 = (120.0, 92.0),
    hand_state: str = "open",
    shoulder_half_w: float = 11.5,
    hip_half_w: float = 8.5,
    proportions: dict[str, float] | None = None,
) -> list[Bone]:
    """Build a front-view bilateral humanoid skeleton with V-taper torso."""
    if hand_state not in HUMANOID_HAND_STATES:
        raise ValueError(
            f"Unsupported hand_state '{hand_state}'. Expected one of {sorted(HUMANOID_HAND_STATES)}"
        )
    p = {**DEFAULT_PROPORTIONS, **(proportions or {})}
    return [
        Bone(
            id="torso",
            length=p["torso"],
            origin=hip_origin,
            angle=-90.0,
            layer=0,
            shape={
                "type": "polygon",
                "points": [
                    [0.0, -hip_half_w],
                    [p["torso"], -shoulder_half_w],
                    [p["torso"], shoulder_half_w],
                    [0.0, hip_half_w],
                ],
                "role": "fg",
                "stroke_width": 2.4,
            },
        ),
        Bone(
            id="head",
            parent="torso",
            parent_attach="tip",
            length=p["neck_head"],
            angle=-90.0,
            layer=1,
            shape=_head_shape(p["neck_head"], p["head_r"], role="fg"),
        ),
        Bone(
            id="l_upper_arm",
            parent="torso",
            parent_attach="tip",
            origin=(0.0, -shoulder_half_w),
            length=p["upper_arm"],
            angle=105.0,
            layer=2,
            shape={"type": "tapered", "w0": 7.0, "w1": 5.4, "role": "fg"},
        ),
        Bone(
            id="l_forearm",
            parent="l_upper_arm",
            length=p["forearm"],
            angle=95.0,
            layer=2,
            shape={"type": "tapered", "w0": 5.4, "w1": 4.0, "role": "fg"},
            end_effector={"type": hand_state, "role": "fg", "size": 0.95},
        ),
        Bone(
            id="r_upper_arm",
            parent="torso",
            parent_attach="tip",
            origin=(0.0, shoulder_half_w),
            length=p["upper_arm"],
            angle=75.0,
            layer=2,
            shape={"type": "tapered", "w0": 7.0, "w1": 5.4, "role": "fg"},
        ),
        Bone(
            id="r_forearm",
            parent="r_upper_arm",
            length=p["forearm"],
            angle=85.0,
            layer=2,
            shape={"type": "tapered", "w0": 5.4, "w1": 4.0, "role": "fg"},
            end_effector={"type": hand_state, "role": "fg", "size": 0.95},
        ),
        Bone(
            id="l_thigh",
            parent="torso",
            parent_attach="origin",
            origin=(-hip_half_w, 0.0),
            length=p["thigh"],
            angle=90.0,
            layer=1,
            shape={"type": "tapered", "w0": 9.8, "w1": 7.2, "role": "fg"},
        ),
        Bone(
            id="l_shin",
            parent="l_thigh",
            length=p["shin"],
            angle=90.0,
            layer=1,
            shape={"type": "tapered", "w0": 7.0, "w1": 4.8, "role": "fg"},
        ),
        Bone(
            id="r_thigh",
            parent="torso",
            parent_attach="origin",
            origin=(hip_half_w, 0.0),
            length=p["thigh"],
            angle=90.0,
            layer=1,
            shape={"type": "tapered", "w0": 9.8, "w1": 7.2, "role": "fg"},
        ),
        Bone(
            id="r_shin",
            parent="r_thigh",
            length=p["shin"],
            angle=90.0,
            layer=1,
            shape={"type": "tapered", "w0": 7.0, "w1": 4.8, "role": "fg"},
        ),
    ]


def build_front_humanoid_rig(
    *,
    name: str = "Front Humanoid Rig",
    hip_origin: Vec2 = (120.0, 92.0),
    hand_state: str = "open",
    tracks: list[Track] | None = None,
    dur: float = 2.4,
    floor_y: float = 136.0,
    shadow: dict[str, Any] | None = None,
) -> Rig:
    """Create a ready-to-compile front-view bilateral humanoid Rig."""
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=24,
        static_t=0.5,
        floor_y=floor_y,
        shadow=shadow,
        bones=tuple(build_front_humanoid_bones(hip_origin=hip_origin, hand_state=hand_state)),
        tracks=tuple(tracks or []),
    )


# Re-export gait/movement builders via lazy wrappers to avoid circular imports.
def build_walk_cycle_rig(**kwargs: Any) -> Rig:
    from .humanoid_gaits import build_walk_cycle_rig as _impl

    return _impl(**kwargs)


def build_run_cycle_rig(**kwargs: Any) -> Rig:
    from .humanoid_gaits import build_run_cycle_rig as _impl

    return _impl(**kwargs)


def build_sit_to_stand_rig(**kwargs: Any) -> Rig:
    from .humanoid_gaits import build_sit_to_stand_rig as _impl

    return _impl(**kwargs)
