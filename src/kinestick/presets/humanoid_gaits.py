"""Humanoid gait and movement presets (Winter walk, run cycle, sit-to-stand).

Pure stdlib only. Re-exported from kinestick.presets.humanoid for convenience.
"""

from __future__ import annotations

import math
from typing import Any

from ..rig import Rig, Track
from .humanoid import DEFAULT_PROPORTIONS, build_side_humanoid_bones

# Normative sagittal-plane human walking gait curves (0% -> 100% cycle at 10% intervals),
# adapted from David Winter's normative gait dataset:
#   hip:   +flexion / -extension (deg)
#   knee:  +flexion (deg, double-peak: ~15 deg loading shock absorption, ~60 deg swing)
#   ankle: +dorsiflexion / -plantarflexion (deg relative to 90 deg neutral shank-foot)
_WINTER_TS: tuple[float, ...] = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
_WINTER_HIP: tuple[float, ...] = (25.0, 20.0, 10.0, 0.0, -10.0, -15.0, -10.0, 5.0, 15.0, 20.0, 25.0)
_WINTER_KNEE: tuple[float, ...] = (5.0, 15.0, 5.0, 0.0, 0.0, 5.0, 40.0, 60.0, 30.0, 5.0, 5.0)
_WINTER_ANKLE: tuple[float, ...] = (0.0, -5.0, 5.0, 10.0, 15.0, -10.0, -5.0, -2.0, 0.0, 0.0, 0.0)
_WINTER_TOE: tuple[float, ...] = (0.0, 0.0, 0.0, -6.0, -22.0, -34.0, -12.0, 0.0, 0.0, 0.0, 0.0)


def _sample_periodic_curve(vals: tuple[float, ...], t: float) -> float:
    """Linearly interpolate a closed periodic curve defined on _WINTER_TS."""
    u = t % 1.0
    for i in range(len(_WINTER_TS) - 1):
        t0, t1 = _WINTER_TS[i], _WINTER_TS[i + 1]
        if t0 <= u <= t1:
            frac = (u - t0) / (t1 - t0)
            return vals[i] + (vals[i + 1] - vals[i]) * frac
    return vals[0]


def _winter_foot_world_deg(t: float) -> float:
    """Return world angle of the foot: flat (0 deg) in stance, Winter ankle in swing."""
    u = t % 1.0
    if u < 0.1:
        # Heel-strike rocker: lowers smoothly from -10 deg to flat (0 deg).
        return -10.0 * (1.0 - u / 0.1)
    if u <= 0.32:
        # Foot-flat stance: dead horizontal along floor_y.
        return 0.0
    if u <= 0.55:
        # Heel-off / push-off roll while toe stays pinned at 0 deg.
        return 28.0 * ((u - 0.32) / 0.23)
    # Swing: follow Winter's compact relative ankle curve (-5 -> -2 -> 0 deg clinical)
    # so the foot trails naturally with the bent shin instead of over-dorsiflexing.
    shin_a = _winter_shin_world_deg(u)
    ankle_clinical = _sample_periodic_curve(_WINTER_ANKLE, u)
    return shin_a - 90.0 - ankle_clinical


def _winter_shin_world_deg(t: float) -> float:
    thigh_a = 90.0 - _sample_periodic_curve(_WINTER_HIP, t)
    return thigh_a + _sample_periodic_curve(_WINTER_KNEE, t)


def _winter_toe_local_deg(t: float) -> float:
    """Keep the toe segment flush with the floor (world angle 0 deg) during stance (0.1..0.55)."""
    u = t % 1.0
    if 0.1 <= u <= 0.55:
        local = -_winter_foot_world_deg(u)
        return max(-70.0, min(15.0, local))
    if 0.55 < u < 0.7:
        frac = (u - 0.55) / 0.15
        start = max(-70.0, min(15.0, -_winter_foot_world_deg(0.55)))
        return start * (1.0 - frac)
    return 0.0


def _leg_lowest_rel_y(t: float, p: dict[str, float]) -> float:
    """Compute lowest foot/toe bottom offset relative to hip.y using Winter's kinematics."""

    thigh_a = 90.0 - _sample_periodic_curve(_WINTER_HIP, t)
    shin_a = thigh_a + _sample_periodic_curve(_WINTER_KNEE, t)
    foot_a = _winter_foot_world_deg(t)
    toe_a = foot_a + _winter_toe_local_deg(t)

    y_knee = p["thigh"] * math.sin(math.radians(thigh_a))
    y_ankle = y_knee + p["shin"] * math.sin(math.radians(shin_a))
    y_ball = y_ankle + p["foot"] * math.sin(math.radians(foot_a))
    y_toe = y_ball + p["toe"] * math.sin(math.radians(toe_a))
    # Include capsule half-width clearance (shin distal=2.6, foot=1.7, toe=1.4).
    return max(y_ankle + 2.6, y_ball + 1.7, y_toe + 1.4)


def build_walk_cycle_rig(
    *,
    name: str = "Humanoid Walk Cycle",
    dur: float = 1.4,
    floor_y: float = 136.0,
    rom_overrides: dict[str, tuple[float, float] | None] | None = None,
) -> Rig:
    """Build a natural walking cycle driven by David Winter's normative gait kinematics.

    Uses local (parent-relative) FK for knees, ankles, and toes so double-peak knee
    flexion, ankle dorsiflexion/plantarflexion, and flat ground-pinned toes during
    stance roll cleanly. Hip vertical position is derived at each sample from the
    lowest stance foot/toe so the figure bounces naturally without floating or clipping.
    """
    p = DEFAULT_PROPORTIONS
    hip_kfs: list[dict[str, Any]] = []
    hip_ang_kfs: list[dict[str, Any]] = []
    for t in _WINTER_TS:
        lowest = max(_leg_lowest_rel_y(t, p), _leg_lowest_rel_y(t + 0.5, p))
        hip_y = round(floor_y - 0.6 - lowest, 2)
        hip_kfs.append({"t": t, "pos": [120.0, hip_y], "easing": "linear"})
        # Subtle trunk lean oscillating with the stride (forward lean ~6 deg +/- 2 deg).
        lean = -84.0 + (2.0 if t in (0.1, 0.6) else (-2.0 if t in (0.3, 0.8) else 0.0))
        hip_ang_kfs.append({"t": t, "angle": lean, "easing": "ease_in_out"})

    def _shifted_kfs(vals: tuple[float, ...], shift: float, fn) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "t": t,
                "angle": round(fn(_sample_periodic_curve(vals, t + shift)), 2),
                "easing": "linear",
            }
            for t in _WINTER_TS
        )

    def _foot_local_kfs(shift: float) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "t": t,
                "angle": round(
                    max(
                        -132.0,
                        min(
                            -48.0,
                            _winter_foot_world_deg(t + shift) - _winter_shin_world_deg(t + shift),
                        ),
                    ),
                    2,
                ),
                "easing": "linear",
            }
            for t in _WINTER_TS
        )

    def _toe_kfs(shift: float) -> tuple[dict[str, Any], ...]:
        return tuple(
            {"t": t, "angle": round(_winter_toe_local_deg(t + shift), 2), "easing": "linear"}
            for t in _WINTER_TS
        )

    # Relaxed counter-swinging arm curves (elbow bends more forward than backward).
    arm_kfs = tuple(
        {
            "t": t,
            "angle": round(90.0 + _sample_periodic_curve(_WINTER_HIP, t) * 0.78, 2),
            "easing": "linear",
        }
        for t in _WINTER_TS
    )
    far_arm_kfs = tuple(
        {
            "t": t,
            "angle": round(90.0 + _sample_periodic_curve(_WINTER_HIP, t + 0.5) * 0.78, 2),
            "easing": "linear",
        }
        for t in _WINTER_TS
    )
    elbow_kfs = tuple(
        {
            "t": t,
            "angle": round(
                -20.0
                + max(0.0, -_sample_periodic_curve(_WINTER_HIP, t)) * 1.1
                - max(0.0, _sample_periodic_curve(_WINTER_HIP, t)) * 0.45,
                2,
            ),
            "easing": "linear",
        }
        for t in _WINTER_TS
    )
    far_elbow_kfs = tuple(
        {
            "t": t,
            "angle": round(
                -20.0
                + max(0.0, -_sample_periodic_curve(_WINTER_HIP, t + 0.5)) * 1.1
                - max(0.0, _sample_periodic_curve(_WINTER_HIP, t + 0.5)) * 0.45,
                2,
            ),
            "easing": "linear",
        }
        for t in _WINTER_TS
    )

    tracks = [
        Track(type="fk", bone="hip", target="origin", keyframes=tuple(hip_kfs)),
        Track(type="fk", bone="hip", target="angle", keyframes=tuple(hip_ang_kfs)),
        Track(
            type="fk",
            bone="head",
            angle_space="world",
            keyframes=(
                {"t": 0.0, "angle": -88.0, "easing": "ease_in_out"},
                {"t": 1.0, "angle": -88.0, "easing": "ease_in_out"},
            ),
        ),
        Track(
            type="fk",
            bone="thigh",
            angle_space="world",
            keyframes=_shifted_kfs(_WINTER_HIP, 0.0, lambda h: 90.0 - h),
        ),
        Track(
            type="fk",
            bone="shin",
            angle_space="local",
            keyframes=_shifted_kfs(_WINTER_KNEE, 0.0, lambda k: k),
        ),
        Track(
            type="fk",
            bone="foot",
            angle_space="local",
            keyframes=_foot_local_kfs(0.0),
        ),
        Track(
            type="fk",
            bone="toe",
            angle_space="local",
            keyframes=_toe_kfs(0.0),
        ),
        Track(
            type="fk",
            bone="far_thigh",
            angle_space="world",
            keyframes=_shifted_kfs(_WINTER_HIP, 0.5, lambda h: 90.0 - h),
        ),
        Track(
            type="fk",
            bone="far_shin",
            angle_space="local",
            keyframes=_shifted_kfs(_WINTER_KNEE, 0.5, lambda k: k),
        ),
        Track(
            type="fk",
            bone="far_foot",
            angle_space="local",
            keyframes=_foot_local_kfs(0.5),
        ),
        Track(
            type="fk",
            bone="far_toe",
            angle_space="local",
            keyframes=_toe_kfs(0.5),
        ),
        Track(type="fk", bone="upper_arm", angle_space="world", keyframes=arm_kfs),
        Track(type="fk", bone="forearm", angle_space="local", keyframes=elbow_kfs),
        Track(type="fk", bone="far_upper_arm", angle_space="world", keyframes=far_arm_kfs),
        Track(type="fk", bone="far_forearm", angle_space="local", keyframes=far_elbow_kfs),
    ]
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=12,
        static_t=0.7,
        floor_y=floor_y,
        shadow={"cx": 120.0, "y": floor_y, "rx": 24.0, "ry": 2.8, "opacity": 0.5},
        bones=tuple(
            build_side_humanoid_bones(
                hip_origin=tuple(hip_kfs[0]["pos"]),
                hand_state="open",
                include_toes=True,
                use_default_rom=True,
                rom_overrides=rom_overrides,
            )
        ),
        tracks=tuple(tracks),
    )


# Running gait curve (~10% flight, deeper swing knee flexion ~95 deg, sharper forward lean).
_RUN_HIP: tuple[float, ...] = (32.0, 24.0, 10.0, -8.0, -22.0, -18.0, 8.0, 34.0, 42.0, 38.0, 32.0)
_RUN_KNEE: tuple[float, ...] = (15.0, 35.0, 20.0, 10.0, 20.0, 65.0, 95.0, 80.0, 42.0, 20.0, 15.0)
_RUN_ANKLE: tuple[float, ...] = (5.0, 10.0, 18.0, -15.0, -22.0, -10.0, 0.0, 5.0, 5.0, 5.0, 5.0)
_RUN_TOE: tuple[float, ...] = (0.0, 0.0, -12.0, -34.0, -20.0, -6.0, 0.0, 0.0, 0.0, 0.0, 0.0)


def _run_lowest_rel_y(t: float, p: dict[str, float]) -> float:

    thigh_a = 90.0 - _sample_periodic_curve(_RUN_HIP, t)
    shin_a = thigh_a + _sample_periodic_curve(_RUN_KNEE, t)
    foot_a = shin_a - 90.0 - _sample_periodic_curve(_RUN_ANKLE, t)
    toe_a = foot_a + _sample_periodic_curve(_RUN_TOE, t)
    y_knee = p["thigh"] * math.sin(math.radians(thigh_a))
    y_ankle = y_knee + p["shin"] * math.sin(math.radians(shin_a))
    y_ball = y_ankle + p["foot"] * math.sin(math.radians(foot_a))
    y_toe = y_ball + p["toe"] * math.sin(math.radians(toe_a))
    return max(y_ankle + 2.6, y_ball + 1.7, y_toe + 1.4)


def build_run_cycle_rig(
    *,
    name: str = "Humanoid Run Cycle",
    dur: float = 0.8,
    floor_y: float = 136.0,
    rom_overrides: dict[str, tuple[float, float] | None] | None = None,
) -> Rig:
    """Build a natural running cycle with double-float bounce and sharper forward lean."""
    p = DEFAULT_PROPORTIONS
    hip_kfs: list[dict[str, Any]] = []
    hip_ang_kfs: list[dict[str, Any]] = []
    for t in _WINTER_TS:
        lowest = max(_run_lowest_rel_y(t, p), _run_lowest_rel_y(t + 0.5, p))
        # Subtle extra flight lift around toe-off (0.4 and 0.9).
        flight = 4.5 if t in (0.4, 0.9) else (2.5 if t in (0.3, 0.8) else 0.0)
        hip_y = round(floor_y - 0.8 - lowest - flight, 2)
        hip_kfs.append({"t": t, "pos": [120.0, hip_y], "easing": "spline"})
        hip_ang_kfs.append(
            {"t": t, "angle": -76.0 + (2.0 if t in (0.1, 0.6) else -1.5), "easing": "spline"}
        )

    def _run_kfs(vals: tuple[float, ...], shift: float, fn) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "t": t,
                "angle": round(fn(_sample_periodic_curve(vals, t + shift)), 2),
                "easing": "spline",
            }
            for t in _WINTER_TS
        )

    arm_kfs = tuple(
        {
            "t": t,
            "angle": round(86.0 + _sample_periodic_curve(_RUN_HIP, t) * 0.9, 2),
            "easing": "spline",
        }
        for t in _WINTER_TS
    )
    far_arm_kfs = tuple(
        {
            "t": t,
            "angle": round(86.0 + _sample_periodic_curve(_RUN_HIP, t + 0.5) * 0.9, 2),
            "easing": "spline",
        }
        for t in _WINTER_TS
    )
    tracks = [
        Track(type="fk", bone="hip", target="origin", keyframes=tuple(hip_kfs)),
        Track(type="fk", bone="hip", target="angle", keyframes=tuple(hip_ang_kfs)),
        Track(
            type="fk",
            bone="head",
            angle_space="world",
            keyframes=({"t": 0.0, "angle": -82.0}, {"t": 1.0, "angle": -82.0}),
        ),
        Track(
            type="fk",
            bone="thigh",
            angle_space="world",
            keyframes=_run_kfs(_RUN_HIP, 0.0, lambda h: 90.0 - h),
        ),
        Track(
            type="fk",
            bone="shin",
            angle_space="local",
            keyframes=_run_kfs(_RUN_KNEE, 0.0, lambda k: k),
        ),
        Track(
            type="fk",
            bone="foot",
            angle_space="local",
            keyframes=_run_kfs(_RUN_ANKLE, 0.0, lambda a: -90.0 - a),
        ),
        Track(
            type="fk",
            bone="toe",
            angle_space="local",
            keyframes=_run_kfs(_RUN_TOE, 0.0, lambda to: to),
        ),
        Track(
            type="fk",
            bone="far_thigh",
            angle_space="world",
            keyframes=_run_kfs(_RUN_HIP, 0.5, lambda h: 90.0 - h),
        ),
        Track(
            type="fk",
            bone="far_shin",
            angle_space="local",
            keyframes=_run_kfs(_RUN_KNEE, 0.5, lambda k: k),
        ),
        Track(
            type="fk",
            bone="far_foot",
            angle_space="local",
            keyframes=_run_kfs(_RUN_ANKLE, 0.5, lambda a: -90.0 - a),
        ),
        Track(
            type="fk",
            bone="far_toe",
            angle_space="local",
            keyframes=_run_kfs(_RUN_TOE, 0.5, lambda to: to),
        ),
        Track(type="fk", bone="upper_arm", angle_space="world", keyframes=arm_kfs),
        Track(
            type="fk",
            bone="forearm",
            angle_space="local",
            keyframes=({"t": 0.0, "angle": -82.0}, {"t": 1.0, "angle": -82.0}),
        ),
        Track(type="fk", bone="far_upper_arm", angle_space="world", keyframes=far_arm_kfs),
        Track(
            type="fk",
            bone="far_forearm",
            angle_space="local",
            keyframes=({"t": 0.0, "angle": -82.0}, {"t": 1.0, "angle": -82.0}),
        ),
    ]
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=11,
        static_t=0.7,
        floor_y=floor_y,
        shadow={"cx": 120.0, "y": floor_y, "rx": 24.0, "ry": 2.8, "opacity": 0.45},
        bones=tuple(
            build_side_humanoid_bones(
                hip_origin=tuple(hip_kfs[0]["pos"]),
                hand_state="grip",
                include_toes=True,
                use_default_rom=True,
                rom_overrides=rom_overrides,
            )
        ),
        tracks=tuple(tracks),
    )


def build_sit_to_stand_rig(
    *,
    name: str = "Sit to Stand",
    dur: float = 3.0,
    floor_y: float = 136.0,
    rom_overrides: dict[str, tuple[float, float] | None] | None = None,
) -> Rig:
    """Build a normative sit-to-stand cycle (momentum transfer -> lift -> stand -> sit)."""
    ankle_y = floor_y - 2.6
    tracks = [
        Track(
            type="fk",
            bone="hip",
            target="origin",
            keyframes=(
                {"t": 0.0, "pos": [98.0, 108.0], "easing": "ease_in_out"},
                {"t": 0.25, "pos": [108.0, 103.0], "easing": "ease_in_out"},
                {"t": 0.5, "pos": [120.0, 82.0], "easing": "ease_in_out"},
                {"t": 0.65, "pos": [120.0, 82.0], "easing": "ease_in_out"},
                {"t": 1.0, "pos": [98.0, 108.0], "easing": "ease_in_out"},
            ),
        ),
        Track(
            type="fk",
            bone="hip",
            target="angle",
            keyframes=(
                {"t": 0.0, "angle": -90.0, "easing": "ease_in_out"},
                {"t": 0.25, "angle": -54.0, "easing": "ease_in_out"},
                {"t": 0.5, "angle": -88.0, "easing": "ease_in_out"},
                {"t": 0.65, "angle": -88.0, "easing": "ease_in_out"},
                {"t": 1.0, "angle": -90.0, "easing": "ease_in_out"},
            ),
        ),
        Track(
            type="fk",
            bone="head",
            angle_space="world",
            keyframes=(
                {"t": 0.0, "angle": -88.0, "easing": "ease_in_out"},
                {"t": 0.25, "angle": -62.0, "easing": "ease_in_out"},
                {"t": 0.5, "angle": -88.0, "easing": "ease_in_out"},
                {"t": 1.0, "angle": -88.0, "easing": "ease_in_out"},
            ),
        ),
        Track(
            type="ik_2bone",
            bones=("thigh", "shin"),
            bend_sign=-1,
            keyframes=(
                {"t": 0.0, "target": [124.0, ankle_y], "easing": "linear"},
                {"t": 1.0, "target": [124.0, ankle_y], "easing": "linear"},
            ),
        ),
        Track(
            type="ik_2bone",
            bones=("far_thigh", "far_shin"),
            bend_sign=-1,
            keyframes=(
                {"t": 0.0, "target": [120.0, ankle_y], "easing": "linear"},
                {"t": 1.0, "target": [120.0, ankle_y], "easing": "linear"},
            ),
        ),
        Track(
            type="fk",
            bone="foot",
            angle_space="world",
            keyframes=({"t": 0.0, "angle": 0.0}, {"t": 1.0, "angle": 0.0}),
        ),
        Track(
            type="fk",
            bone="far_foot",
            angle_space="world",
            keyframes=({"t": 0.0, "angle": 0.0}, {"t": 1.0, "angle": 0.0}),
        ),
        Track(
            type="fk",
            bone="upper_arm",
            angle_space="world",
            keyframes=(
                {"t": 0.0, "angle": 64.0, "easing": "ease_in_out"},
                {"t": 0.28, "angle": 20.0, "easing": "ease_in_out"},
                {"t": 0.5, "angle": 86.0, "easing": "ease_in_out"},
                {"t": 0.65, "angle": 86.0, "easing": "ease_in_out"},
                {"t": 1.0, "angle": 64.0, "easing": "ease_in_out"},
            ),
        ),
        Track(
            type="fk",
            bone="forearm",
            angle_space="local",
            keyframes=(
                {"t": 0.0, "angle": -48.0, "easing": "ease_in_out"},
                {"t": 0.28, "angle": -18.0, "easing": "ease_in_out"},
                {"t": 0.5, "angle": -14.0, "easing": "ease_in_out"},
                {"t": 1.0, "angle": -48.0, "easing": "ease_in_out"},
            ),
        ),
    ]
    return Rig(
        name=name,
        viewbox=(0.0, 0.0, 240.0, 160.0),
        dur=dur,
        samples=14,
        static_t=0.5,
        floor_y=floor_y,
        shadow={"cx": 116.0, "y": floor_y, "rx": 26.0, "ry": 2.8, "opacity": 0.48},
        bones=tuple(
            build_side_humanoid_bones(
                hip_origin=(98.0, 108.0),
                hand_state="open",
                include_toes=False,
                use_default_rom=True,
                rom_overrides=rom_overrides,
            )
        ),
        tracks=tuple(tracks),
    )
