"""Optional domain-specific rig presets and shared template registry."""

from __future__ import annotations

from collections.abc import Callable

from ..rig import Rig

TEMPLATE_NAMES: tuple[str, ...] = (
    "robot-arm",
    "walk-cycle",
    "run-cycle",
    "sit-to-stand",
    "quadruped",
)


def _builders() -> dict[str, Callable[[], Rig]]:
    from .humanoid_gaits import build_run_cycle_rig, build_sit_to_stand_rig, build_walk_cycle_rig
    from .quadruped import build_quadruped_rig
    from .robotics import build_planar_arm_rig

    return {
        "robot-arm": build_planar_arm_rig,
        "walk-cycle": build_walk_cycle_rig,
        "run-cycle": build_run_cycle_rig,
        "sit-to-stand": build_sit_to_stand_rig,
        "quadruped": build_quadruped_rig,
    }


def get_template_rig(name: str) -> Rig:
    """Build and return a preset Rig by template name."""
    builders = _builders()
    if name not in builders:
        raise ValueError(f"Unknown template '{name}'. Expected one of {sorted(builders)}")
    return builders[name]()


__all__ = [
    "TEMPLATE_NAMES",
    "get_template_rig",
    "humanoid",
    "humanoid_gaits",
    "plyo",
    "quadruped",
    "robotics",
]
