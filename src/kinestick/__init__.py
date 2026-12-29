"""kinestick: Zero-dependency 2D FK/IK/FABRIK to deterministic SMIL SVG compiler."""

from __future__ import annotations

from .emit_smil import emit_svg
from .kinematics import (
    dist,
    fk,
    is_quad_self_intersecting,
    lerp,
    lerp2,
    quad_winding_sign,
    smooth_ramp,
    solve_fabrik,
    solve_ik_2bone,
    solve_ik_2bone_foreshortened,
    unwrap_angles,
)
from .rig import Bone, EndEffectorState, Prop, Rig, Track
from .spec import SpecError, load_spec, rig_to_spec, spec_to_rig, validate_spec
from .validator import Diagnostic, validate_quad, validate_rig, validate_svg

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
    "is_quad_self_intersecting",
    "quad_winding_sign",
    "smooth_ramp",
    "lerp",
    "lerp2",
    "load_spec",
    "rig_to_spec",
    "solve_fabrik",
    "solve_ik_2bone",
    "solve_ik_2bone_foreshortened",
    "spec_to_rig",
    "unwrap_angles",
    "validate_quad",
    "validate_rig",
    "validate_spec",
    "validate_svg",
]
