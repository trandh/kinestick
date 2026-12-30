"""kinestick: Zero-dependency 2D FK/IK/FABRIK to deterministic SMIL SVG compiler."""

from __future__ import annotations

from .emit_smil import emit_svg
from .kinematics import (
    arc_lerp2,
    dist,
    ease_accelerate,
    ease_fast_out,
    fk,
    flush_cap_offset,
    is_quad_self_intersecting,
    lead_lag,
    lerp,
    lerp2,
    quad_winding_sign,
    smooth_ramp,
    solve_fabrik,
    solve_ik_2bone,
    solve_ik_2bone_foreshortened,
    solve_root_y_for_reach,
    step_off_edge,
    unwrap_angles,
)
from .rig import Bone, EndEffectorState, Prop, Rig, Track
from .spec import SpecError, load_spec, rig_to_spec, spec_to_rig, validate_spec
from .validator import (
    Diagnostic,
    suggest_samples_for_budget,
    validate_cap_alignment,
    validate_chain_slack,
    validate_quad,
    validate_rig,
    validate_svg,
)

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
    "arc_lerp2",
    "dist",
    "ease_accelerate",
    "ease_fast_out",
    "emit_svg",
    "fk",
    "flush_cap_offset",
    "is_quad_self_intersecting",
    "lead_lag",
    "quad_winding_sign",
    "smooth_ramp",
    "lerp",
    "lerp2",
    "load_spec",
    "rig_to_spec",
    "solve_fabrik",
    "solve_ik_2bone",
    "solve_ik_2bone_foreshortened",
    "solve_root_y_for_reach",
    "spec_to_rig",
    "step_off_edge",
    "suggest_samples_for_budget",
    "unwrap_angles",
    "validate_cap_alignment",
    "validate_chain_slack",
    "validate_quad",
    "validate_rig",
    "validate_spec",
    "validate_svg",
]
