"""Semantic and SVG invariant validator emitting structured diagnostics.

Pure stdlib only. Every diagnostic serializes to:
    {"code", "severity", "bone", "t", "detail", "hint"}
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from typing import Any

from .kinematics import wrap_angle_deg
from .rig import Rig, evaluate_rig
from .shapes import effector_tip_offset, shape_bottom_offset

DEFAULT_MAX_BYTES = 15_360
DEFAULT_FLOOR_TOL = 1.0
DEFAULT_ROM_TOL = 0.5
DEFAULT_LOOP_POS_TOL = 1.5
DEFAULT_LOOP_ANGLE_TOL = 4.0
DEFAULT_PROP_JUMP_TOL = 2.0
DEFAULT_PROP_ANGLE_JUMP_TOL = 8.0


_shape_half_thickness = shape_bottom_offset


@dataclass(frozen=True)
class Diagnostic:
    """Machine-readable validation diagnostic."""

    code: str
    severity: str  # "error" | "warning"
    bone: str | None
    t: float | None
    detail: str
    hint: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _parse_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        val = float(raw)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def _parse_viewbox(root: ET.Element) -> tuple[float, float, float, float]:
    raw = root.get("viewBox")
    if raw:
        parts = raw.replace(",", " ").split()
        if len(parts) == 4:
            vals = [_parse_float(p) for p in parts]
            if all(v is not None for v in vals):
                return (vals[0], vals[1], vals[2], vals[3])  # type: ignore[return-value]
    return (0.0, 0.0, 240.0, 160.0)


def _extract_floor_y(root: ET.Element) -> float | None:
    for elem in root.iter():
        if _strip_ns(elem.tag) != "line":
            continue
        cls = set((elem.get("class") or "").split())
        if "floor" not in cls:
            continue
        y1 = _parse_float(elem.get("y1"))
        y2 = _parse_float(elem.get("y2"))
        if y1 is not None and y2 is not None and abs(y1 - y2) < 0.5:
            return y1
    return None


def _check_smil_element(elem: ET.Element, parent: ET.Element | None) -> list[Diagnostic]:
    diags: list[Diagnostic] = []
    tag = _strip_ns(elem.tag)
    attr_name = elem.get("attributeName", "?")

    if tag == "animateTransform" and parent is not None and _strip_ns(parent.tag) == "g":
        if not parent.get("transform"):
            diags.append(
                Diagnostic(
                    code="SMIL_INVALID",
                    severity="error",
                    bone=None,
                    t=None,
                    detail=f"<animateTransform attributeName='{attr_name}'> parent <g> lacks static frame-0 transform attribute.",
                    hint='Add a static transform="translate(...)" or transform="rotate(...)" matching frame 0.',
                )
            )

    raw_values = elem.get("values")
    values: list[str] | None = None
    if raw_values is not None:
        if raw_values.endswith(";") or raw_values.startswith(";"):
            diags.append(
                Diagnostic(
                    code="SMIL_INVALID",
                    severity="error",
                    bone=None,
                    t=None,
                    detail=f"<{tag} attributeName='{attr_name}'> values has leading or trailing semicolon.",
                    hint="Remove leading/trailing ';' from SMIL values list (Safari rejects empty tokens).",
                )
            )
        values = [tok.strip() for tok in raw_values.split(";")]
        if any(tok == "" for tok in values):
            diags.append(
                Diagnostic(
                    code="SMIL_INVALID",
                    severity="error",
                    bone=None,
                    t=None,
                    detail=f"<{tag} attributeName='{attr_name}'> values contains an empty token.",
                    hint="Ensure every semicolon-delimited SMIL value is non-empty.",
                )
            )

    raw_kt = elem.get("keyTimes")
    if raw_kt is not None:
        if raw_kt.endswith(";") or raw_kt.startswith(";"):
            diags.append(
                Diagnostic(
                    code="SMIL_INVALID",
                    severity="error",
                    bone=None,
                    t=None,
                    detail=f"<{tag} attributeName='{attr_name}'> keyTimes has leading or trailing semicolon.",
                    hint="Remove trailing ';' from keyTimes.",
                )
            )
        tokens = [tok.strip() for tok in raw_kt.split(";")]
        kts = [_parse_float(tok) for tok in tokens]
        if any(v is None for v in kts):
            diags.append(
                Diagnostic(
                    code="SMIL_INVALID",
                    severity="error",
                    bone=None,
                    t=None,
                    detail=f"<{tag} attributeName='{attr_name}'> keyTimes contains non-numeric token.",
                    hint="Use strictly increasing floats from 0 to 1 in keyTimes.",
                )
            )
        else:
            nums = [float(v) for v in kts]  # type: ignore[arg-type]
            if values is not None and len(nums) != len(values):
                diags.append(
                    Diagnostic(
                        code="SMIL_INVALID",
                        severity="error",
                        bone=None,
                        t=None,
                        detail=f"<{tag}> len(keyTimes)={len(nums)} != len(values)={len(values)}.",
                        hint="Emit one keyTime entry per SMIL value.",
                    )
                )
            if not nums or abs(nums[0] - 0.0) > 1e-6 or abs(nums[-1] - 1.0) > 1e-6:
                diags.append(
                    Diagnostic(
                        code="SMIL_INVALID",
                        severity="error",
                        bone=None,
                        t=None,
                        detail=f"<{tag}> keyTimes must start at 0 and end at 1 (got {raw_kt}).",
                        hint="Normalize keyTimes to start at 0 and end at 1.",
                    )
                )
            elif any(nums[i] <= nums[i - 1] for i in range(1, len(nums))):
                diags.append(
                    Diagnostic(
                        code="SMIL_INVALID",
                        severity="error",
                        bone=None,
                        t=None,
                        detail=f"<{tag}> keyTimes must be strictly increasing (got {raw_kt}).",
                        hint="Deduplicate adjacent identical keyTimes before emitting.",
                    )
                )
    return diags


def _parse_translate(raw: str | None) -> tuple[float, float] | None:
    if not raw or "translate(" not in raw:
        return None
    try:
        inside = raw.split("translate(", 1)[1].split(")", 1)[0]
        parts = inside.replace(",", " ").split()
        if len(parts) >= 2:
            x, y = _parse_float(parts[0]), _parse_float(parts[1])
            if x is not None and y is not None:
                return (x, y)
    except Exception:
        return None
    return None


def validate_rig(
    rig: Rig,
    *,
    viewbox_margin: float = 0.0,
    floor_tol: float = DEFAULT_FLOOR_TOL,
    rom_tol: float = DEFAULT_ROM_TOL,
    check_loop_seam: bool = True,
) -> list[Diagnostic]:
    """Check kinematic invariants (VIEWBOX_CLIP, FLOOR_PENETRATION, IK_UNREACHABLE, ROM_VIOLATION, LOOP_SEAM)."""
    diags: list[Diagnostic] = []
    vx, vy, vw, vh = rig.viewbox
    min_x, max_x = vx - viewbox_margin, vx + vw + viewbox_margin
    min_y, max_y = vy - viewbox_margin, vy + vh + viewbox_margin

    n = max(4, int(rig.samples))
    ts = [i / n for i in range(n + 1)]
    seen_clip: set[str] = set()
    seen_floor: set[str] = set()
    seen_ik: set[str] = set()
    seen_rom: set[str] = set()
    first_frame = None
    last_frame = None

    for t in ts:
        fr = evaluate_rig(rig, t)
        if first_frame is None:
            first_frame = fr
        last_frame = fr
        for sf in fr.ik_shortfalls:
            bid = str(sf["bone"])
            if bid in seen_ik:
                continue
            seen_ik.add(bid)
            diags.append(
                Diagnostic(
                    code="IK_UNREACHABLE",
                    severity="error",
                    bone=bid,
                    t=round(t, 3),
                    detail=(
                        f"Target distance {sf['distance']} exceeds chain reach {sf['reach']} "
                        f"(shortfall {sf['shortfall']})."
                    ),
                    hint="Move the IK/FABRIK target closer to the chain root or lengthen the bones.",
                )
            )

        for bone in rig.bones:
            if bone.angle_limits is not None and bone.id not in seen_rom:
                min_lim, max_lim = bone.angle_limits
                parent_ang = fr.bone_angle[bone.parent] if bone.parent is not None else 0.0
                rel_ang = wrap_angle_deg(fr.bone_angle[bone.id] - parent_ang)
                if rel_ang < min_lim - rom_tol or rel_ang > max_lim + rom_tol:
                    seen_rom.add(bone.id)
                    diags.append(
                        Diagnostic(
                            code="ROM_VIOLATION",
                            severity="error",
                            bone=bone.id,
                            t=round(t, 3),
                            detail=(
                                f"Relative angle {rel_ang:.1f}deg outside angle_limits "
                                f"[{min_lim:.1f}, {max_lim:.1f}]."
                            ),
                            hint="Adjust keyframes within angle_limits or widen/remove angle_limits if hyper-flexibility is intended.",
                        )
                    )

            p0 = fr.bone_pos[bone.id]
            p1 = fr.bone_end[bone.id]
            r0, r1 = _shape_half_thickness(bone.shape)
            pts_with_r: list[tuple[float, float, float]] = [(p0[0], p0[1], r0), (p1[0], p1[1], r1)]
            if bone.end_effector is not None:
                st = fr.effector_states.get(bone.id)
                eff_off = effector_tip_offset(bone.end_effector, st.state if st else None)
                rad = math.radians(fr.bone_angle[bone.id])
                pts_with_r.append(
                    (p1[0] + eff_off * math.cos(rad), p1[1] + eff_off * math.sin(rad), 0.0)
                )

            for x, y, r in pts_with_r:
                if bone.id not in seen_clip and (x < min_x or x > max_x or y < min_y or y > max_y):
                    seen_clip.add(bone.id)
                    diags.append(
                        Diagnostic(
                            code="VIEWBOX_CLIP",
                            severity="error",
                            bone=bone.id,
                            t=round(t, 3),
                            detail=(
                                f"Joint/tip ({x:.1f}, {y:.1f}) exits viewBox "
                                f"[{vx:.0f}, {vy:.0f}, {vw:.0f}, {vh:.0f}]."
                            ),
                            hint="Expand viewbox, shift root origin inward, or reduce bone angles/target reach.",
                        )
                    )
                bottom_y = y + r
                if (
                    rig.floor_y is not None
                    and bone.id not in seen_floor
                    and bottom_y > rig.floor_y + floor_tol
                ):
                    seen_floor.add(bone.id)
                    diags.append(
                        Diagnostic(
                            code="FLOOR_PENETRATION",
                            severity="error",
                            bone=bone.id,
                            t=round(t, 3),
                            detail=(
                                f"Bone/shape bottom y={bottom_y:.1f} (center {y:.1f} + r={r:.1f}) "
                                f"penetrates floor_y={rig.floor_y:.1f} "
                                f"by {bottom_y - rig.floor_y:.1f} units (tolerance {floor_tol:.1f})."
                            ),
                            hint="Raise root origin, adjust joint angles/IK target above floor_y, or lower floor_y.",
                        )
                    )

        for prop in rig.props:
            px, py = fr.prop_pos[prop.id]
            if prop.id not in seen_clip and (px < min_x or px > max_x or py < min_y or py > max_y):
                seen_clip.add(prop.id)
                diags.append(
                    Diagnostic(
                        code="VIEWBOX_CLIP",
                        severity="error",
                        bone=prop.id,
                        t=round(t, 3),
                        detail=(
                            f"Prop '{prop.id}' at ({px:.1f}, {py:.1f}) exits viewBox "
                            f"[{vx:.0f}, {vy:.0f}, {vw:.0f}, {vh:.0f}]."
                        ),
                        hint="Adjust prop position or expand viewbox.",
                    )
                )
            if (
                rig.floor_y is not None
                and prop.id not in seen_floor
                and py > rig.floor_y + floor_tol
            ):
                seen_floor.add(prop.id)
                diags.append(
                    Diagnostic(
                        code="FLOOR_PENETRATION",
                        severity="error",
                        bone=prop.id,
                        t=round(t, 3),
                        detail=f"Prop '{prop.id}' y={py:.1f} penetrates floor_y={rig.floor_y:.1f}.",
                        hint="Raise prop resting y or attach offset so it clears floor_y.",
                    )
                )

    if check_loop_seam and rig.tracks and first_frame is not None and last_frame is not None:
        for bone in rig.bones:
            p0 = first_frame.bone_pos[bone.id]
            p1 = last_frame.bone_pos[bone.id]
            drift = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            ang_drift = abs(
                wrap_angle_deg(last_frame.bone_angle[bone.id] - first_frame.bone_angle[bone.id])
            )
            if drift > DEFAULT_LOOP_POS_TOL or ang_drift > DEFAULT_LOOP_ANGLE_TOL:
                diags.append(
                    Diagnostic(
                        code="LOOP_SEAM",
                        severity="error",
                        bone=bone.id,
                        t=1.0,
                        detail=(
                            f"Loop discontinuity: pos drift={drift:.1f}px, "
                            f"angle drift={ang_drift:.1f}deg between t=0 and t=1."
                        ),
                        hint="Match t=1.0 keyframes to t=0.0 so the SMIL loop wraps seamlessly.",
                    )
                )
                break

    # Check prop_attach transitions for instantaneous "magnetic" teleports.
    for track in rig.tracks:
        if track.type != "prop_attach" or track.prop is None or len(track.keyframes) < 2:
            continue
        kfs = track.keyframes
        for i in range(1, len(kfs)):
            prev_kf, curr_kf = kfs[i - 1], kfs[i]
            if bool(prev_kf.get("attached")) == bool(curr_kf.get("attached")):
                continue
            tc = float(curr_kf["t"])
            before = evaluate_rig(rig, max(0.0, tc - 1e-4))
            after = evaluate_rig(rig, tc)
            if track.prop not in before.prop_pos or track.prop not in after.prop_pos:
                continue
            p0, p1 = before.prop_pos[track.prop], after.prop_pos[track.prop]
            jump = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            ang_jump = abs(
                wrap_angle_deg(after.prop_angle[track.prop] - before.prop_angle[track.prop])
            )
            if jump > DEFAULT_PROP_JUMP_TOL or ang_jump > DEFAULT_PROP_ANGLE_JUMP_TOL:
                diags.append(
                    Diagnostic(
                        code="PROP_TELEPORT",
                        severity="error",
                        bone=track.prop,
                        t=round(tc, 3),
                        detail=(
                            f"Prop '{track.prop}' jumps {jump:.1f}px / {ang_jump:.1f}deg "
                            f"when attach state toggles at t={tc:.3f}."
                        ),
                        hint=(
                            "Run `kinestick inspect <spec> --t "
                            f"{tc:.2f} --json` and match the resting prop pos/angle to the attached pose."
                        ),
                    )
                )
    return diags


def validate_svg(
    svg_text: str,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    floor_tol: float = DEFAULT_FLOOR_TOL,
    current_samples: int | None = None,
) -> list[Diagnostic]:
    """Validate serialized SVG XML well-formedness, SMIL rules, static fallback, and byte budget."""
    diags: list[Diagnostic] = []
    byte_size = len(svg_text.encode("utf-8"))
    if byte_size > max_bytes:
        hint = "Lower `samples`, simplify custom paths, or pass a higher `--max-bytes`."
        if current_samples is not None and current_samples > 0:
            suggested = suggest_samples_for_budget(byte_size, max_bytes, current_samples)
            if suggested is not None:
                hint = (
                    f"Try lowering `samples` from {current_samples} to {suggested}, "
                    "simplify custom paths, or pass a higher `--max-bytes`."
                )
        diags.append(
            Diagnostic(
                code="FILE_SIZE_BUDGET",
                severity="error",
                bone=None,
                t=None,
                detail=f"SVG size {byte_size} bytes exceeds budget of {max_bytes} bytes.",
                hint=hint,
            )
        )

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        diags.append(
            Diagnostic(
                code="SMIL_INVALID",
                severity="error",
                bone=None,
                t=None,
                detail=f"Malformed XML: {exc}",
                hint="Ensure all attributes and path data are properly XML-escaped.",
            )
        )
        return diags

    parent_map = {child: parent for parent in root.iter() for child in parent}
    has_static_fallback = False
    vx, vy, vw, vh = _parse_viewbox(root)
    floor_y = _extract_floor_y(root)
    clip_reported = False
    floor_reported = False

    for elem in root.iter():
        tag = _strip_ns(elem.tag)
        cls = set((elem.get("class") or "").split())
        if "static-fallback" in cls:
            has_static_fallback = True
        if tag in ("animate", "animateTransform"):
            diags.extend(_check_smil_element(elem, parent_map.get(elem)))
        # Check animated translate values against viewBox/floor_y when validating standalone SVGs.
        if tag == "animateTransform" and elem.get("type") == "translate":
            raw_vals = elem.get("values") or ""
            for tok in raw_vals.split(";"):
                parts = tok.replace(",", " ").split()
                if len(parts) != 2:
                    continue
                x, y = _parse_float(parts[0]), _parse_float(parts[1])
                if x is None or y is None:
                    continue
                if not clip_reported and (x < vx or x > vx + vw or y < vy or y > vy + vh):
                    clip_reported = True
                    diags.append(
                        Diagnostic(
                            code="VIEWBOX_CLIP",
                            severity="error",
                            bone=None,
                            t=None,
                            detail=f"Animated translate ({x:.1f}, {y:.1f}) exits viewBox [{vx:.0f}, {vy:.0f}, {vw:.0f}, {vh:.0f}].",
                            hint="Keep translated origins inside the SVG viewBox.",
                        )
                    )
                if floor_y is not None and not floor_reported and y > floor_y + floor_tol:
                    floor_reported = True
                    diags.append(
                        Diagnostic(
                            code="FLOOR_PENETRATION",
                            severity="error",
                            bone=None,
                            t=None,
                            detail=f"Animated translate y={y:.1f} penetrates floor_y={floor_y:.1f}.",
                            hint="Raise joint origin above floor_y.",
                        )
                    )
        # Check static top-level bone group transforms when no animateTransform is present.
        if tag == "g" and elem.get("transform") and parent_map.get(elem) is not None:
            p_cls = set((parent_map[elem].get("class") or "").split())
            if "anim-rig" in p_cls:
                xy = _parse_translate(elem.get("transform"))
                if xy is not None:
                    x, y = xy
                    if not clip_reported and (x < vx or x > vx + vw or y < vy or y > vy + vh):
                        clip_reported = True
                        diags.append(
                            Diagnostic(
                                code="VIEWBOX_CLIP",
                                severity="error",
                                bone=None,
                                t=None,
                                detail=f"Group origin ({x:.1f}, {y:.1f}) exits viewBox [{vx:.0f}, {vy:.0f}, {vw:.0f}, {vh:.0f}].",
                                hint="Keep bone origins inside the SVG viewBox.",
                            )
                        )
                    if floor_y is not None and not floor_reported and y > floor_y + floor_tol:
                        floor_reported = True
                        diags.append(
                            Diagnostic(
                                code="FLOOR_PENETRATION",
                                severity="error",
                                bone=None,
                                t=None,
                                detail=f"Group origin y={y:.1f} penetrates floor_y={floor_y:.1f}.",
                                hint="Raise bone origin above floor_y.",
                            )
                        )

    if not has_static_fallback:
        diags.append(
            Diagnostic(
                code="SMIL_INVALID",
                severity="error",
                bone=None,
                t=None,
                detail="Missing .static-fallback group for prefers-reduced-motion.",
                hint="Emit SVGs through kinestick.emit_svg so reduced-motion fallback markup is included.",
            )
        )

    return diags


def validate_quad(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    *,
    label: str = "quad",
    expected_sign: float | None = None,
) -> list[Diagnostic]:
    """Validate that a 4-corner quad is neither self-intersecting nor inverted.

    Catches swapped corner arguments (for example passing ``(bl, br, tr, tl)``
    or ``(bl, br, tl, tr)`` into a front-view torso helper) that silently emit
    twisted bowtie or hourglass silhouettes.
    """
    from .kinematics import is_quad_self_intersecting, quad_winding_sign

    diags: list[Diagnostic] = []
    if is_quad_self_intersecting(p0, p1, p2, p3):
        diags.append(
            Diagnostic(
                code="QUAD_TWISTED",
                severity="error",
                bone=label,
                t=None,
                detail=f"{label} edges self-intersect (bowtie/hourglass corner order).",
                hint="Pass quad corners in consistent perimeter order, e.g. (top_left, top_right, bottom_right, bottom_left).",
            )
        )
        return diags

    area2 = quad_winding_sign(p0, p1, p2, p3)
    if expected_sign is not None and area2 * expected_sign < 0.0:
        diags.append(
            Diagnostic(
                code="QUAD_INVERTED",
                severity="error",
                bone=label,
                t=None,
                detail=f"{label} winding sign ({area2:.1f}) is opposite of expected ({expected_sign:.1f}).",
                hint="Check that top/bottom or left/right corner pairs were not swapped.",
            )
        )
    return diags


def suggest_samples_for_budget(
    svg_bytes: int,
    budget_bytes: int,
    current_samples: int,
    *,
    overhead_bytes: int = 1800,
    min_samples: int = 6,
) -> int | None:
    """Estimate the largest sample count expected to fit within ``budget_bytes``.

    Models total size as ``overhead_bytes + k * current_samples`` and returns a
    conservative integer estimate in ``[min_samples, current_samples - 1]``, or
    ``None`` if the SVG already fits or cannot fit even at ``min_samples``.
    """
    if svg_bytes <= budget_bytes or current_samples <= min_samples:
        return None
    anim_bytes = max(0, svg_bytes - overhead_bytes)
    target_anim = budget_bytes - overhead_bytes
    if anim_bytes <= 0 or target_anim <= 0:
        return None
    bytes_per_sample = anim_bytes / current_samples
    est = int(target_anim // bytes_per_sample)
    if est < min_samples:
        return None
    return min(current_samples - 1, est)


def validate_cap_alignment(
    joint_pos: float,
    surface_pos: float,
    *,
    limb_stroke_w: float,
    body_stroke_w: float = 0.0,
    label: str = "limb",
    tol: float = 0.25,
    up_sign: float = -1.0,
) -> list[Diagnostic]:
    """Warn when a round-capped limb root protrudes beyond its parent body edge.

    In SVG y-down coordinates (``up_sign=-1.0``), checks whether the outer limb cap
    at ``joint_pos + up_sign * limb_stroke_w / 2`` extends past the body outer edge
    at ``surface_pos + up_sign * body_stroke_w / 2`` by more than ``tol``.
    """
    from .kinematics import flush_cap_offset

    direction = -1.0 if up_sign < 0.0 else 1.0
    limb_edge = float(joint_pos) + direction * 0.5 * float(limb_stroke_w)
    body_edge = float(surface_pos) + direction * 0.5 * float(body_stroke_w)
    protrusion = (limb_edge - body_edge) * direction
    if protrusion <= tol:
        return []
    needed = flush_cap_offset(limb_stroke_w, body_stroke_w)
    return [
        Diagnostic(
            code="CAP_PROTRUSION",
            severity="warning",
            bone=label,
            t=None,
            detail=(
                f"{label} stroke cap protrudes {protrusion:.2f}px past body edge "
                f"(limb_w={limb_stroke_w:.1f}, body_w={body_stroke_w:.1f})."
            ),
            hint=f"Offset body edge outward by {needed:.2f}px from the joint center (via flush_cap_offset).",
        )
    ]


def validate_chain_slack(
    root: tuple[float, float],
    target: tuple[float, float],
    l1: float,
    l2: float,
    *,
    label: str = "chain",
    max_slack: float = 0.5,
) -> list[Diagnostic]:
    """Warn when a 2-bone chain has excessive unused reach (accidental bending/slack).

    Useful for validating straight-limb reference poses where ``dist(root, target)``
    should match ``l1 + l2`` (e.g., planted stance legs or locked-out arms).
    """
    reach = float(l1) + float(l2)
    span = math.hypot(float(target[0]) - float(root[0]), float(target[1]) - float(root[1]))
    slack = reach - span
    if slack <= max_slack:
        return []
    return [
        Diagnostic(
            code="CHAIN_SLACK",
            severity="warning",
            bone=label,
            t=None,
            detail=f"{label} has {slack:.2f}px slack (reach={reach:.2f}, span={span:.2f}).",
            hint="Align root height with solve_root_y_for_reach() or verify bone lengths match the pose.",
        )
    ]
