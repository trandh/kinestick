"""kinestick: Zero-dependency 2D FK/IK/FABRIK to deterministic SMIL SVG compiler."""

from __future__ import annotations

from .emit_smil import emit_svg
from .kinematics import (
    dist,
    fk,
    lerp,
    lerp2,
    solve_fabrik,
    solve_ik_2bone,
    unwrap_angles,
)
from .rig import Bone, EndEffectorState, Prop, Rig, Track
from .spec import SpecError, load_spec, rig_to_spec, spec_to_rig, validate_spec
from .validator import Diagnostic, validate_rig, validate_svg

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Bone",
    "Diagnostic",
    "EndEffectorState",
    "Prop",
    "Rig",
    "SpecError",
    "Track",
    "dist",
    "emit_svg",
    "fk",
    "lerp",
    "lerp2",
    "load_spec",
    "rig_to_spec",
    "solve_fabrik",
    "solve_ik_2bone",
    "spec_to_rig",
    "unwrap_angles",
    "validate_rig",
    "validate_spec",
    "validate_svg",
]
