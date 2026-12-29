"""Pure-stdlib deterministic SMIL SVG emitter.

Emits Safari-safe nested <g> translate + unwrapped rotate <animateTransform>,
collapses constant tracks to static transform="...", prunes unused CSS rules,
and uses literal hex fallbacks immediately before every var(--ks-*, ...) rule.
"""

from __future__ import annotations

import re

from .kinematics import Vec2, unwrap_angles
from .rig import DEFAULT_STYLE, EvaluatedFrame, Rig, evaluate_rig
from .shapes import fmt_num, render_end_effector, render_shape

_CLASS_ATTR_RE = re.compile(r'\bclass="([^"]+)"')


def _fmt_key_time(t: float) -> str:
    s = f"{t:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _fmt_dur(seconds: float) -> str:
    s = f"{float(seconds):.2f}".rstrip("0").rstrip(".")
    return f"{s or '0'}s"


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def compress_smil_values(vals: list[str]) -> tuple[list[str], list[str] | None]:
    """Deduplicate interior SMIL hold frames with Safari-safe strictly increasing keyTimes.

    Retains index 0, index N - 1, and any interior index where value changes.
    Returns (vals, None) when no frames were dropped.
    """
    n = len(vals)
    if n <= 2:
        return vals, None
    keep_indices = [0]
    for i in range(1, n - 1):
        if vals[i] != vals[i - 1] or vals[i] != vals[i + 1]:
            keep_indices.append(i)
    keep_indices.append(n - 1)
    if len(keep_indices) == n:
        return vals, None
    comp_vals = [vals[i] for i in keep_indices]
    denom = n - 1
    kt_strs = [
        _fmt_key_time(0.0 if i == 0 else (1.0 if i == denom else i / denom)) for i in keep_indices
    ]
    return comp_vals, kt_strs


def format_animate_tag(attr: str, vals: list[str], dur: str) -> str:
    """Build a Safari-safe <animate> tag, or '' when all values are identical."""
    if len(set(vals)) <= 1:
        return ""
    comp_vals, key_times = compress_smil_values(vals)
    if key_times is not None:
        return (
            f'<animate attributeName="{attr}" values="{";".join(comp_vals)}" '
            f'keyTimes="{";".join(key_times)}" calcMode="linear" '
            f'dur="{dur}" repeatCount="indefinite"/>'
        )
    return (
        f'<animate attributeName="{attr}" values="{";".join(comp_vals)}" '
        f'dur="{dur}" repeatCount="indefinite"/>'
    )


def _format_animate_transform(ttype: str, vals: list[str], dur: str) -> str:
    """Build a Safari-safe <animateTransform>, or '' when all values are identical."""
    if len(set(vals)) <= 1:
        return ""
    comp_vals, key_times = compress_smil_values(vals)
    if key_times is not None:
        return (
            f'<animateTransform attributeName="transform" type="{ttype}" '
            f'values="{";".join(comp_vals)}" keyTimes="{";".join(key_times)}" '
            f'calcMode="linear" dur="{dur}" repeatCount="indefinite"/>'
        )
    return (
        f'<animateTransform attributeName="transform" type="{ttype}" '
        f'values="{";".join(comp_vals)}" dur="{dur}" repeatCount="indefinite"/>'
    )


def _format_nested_group(
    positions: list[Vec2],
    angles_deg: list[float],
    inner_svg: str,
    dur: str,
    *,
    flip_y: bool = False,
) -> str:
    """Emit Safari-safe nested <g> (outer translate, inner rotate) with static frame-0 attrs."""
    unwrapped = unwrap_angles(angles_deg)
    t_vals = [f"{fmt_num(x)} {fmt_num(y)}" for x, y in positions]
    r_vals = [fmt_num(a) for a in unwrapped]
    t_anim = _format_animate_transform("translate", t_vals, dur)
    r_anim = _format_animate_transform("rotate", r_vals, dur)
    mirror = '<g transform="scale(1 -1)">' if flip_y else ""
    mirror_end = "</g>" if flip_y else ""
    rot_part = (
        f'<g transform="rotate({r_vals[0]})">{r_anim}{mirror}{inner_svg}{mirror_end}</g>'
        if r_anim or r_vals[0] != "0"
        else f"{mirror}{inner_svg}{mirror_end}"
    )
    return f'<g transform="translate({t_vals[0]})">{t_anim}{rot_part}</g>'


def _format_static_group(
    pos: Vec2,
    angle_deg: float,
    inner_svg: str,
    *,
    flip_y: bool = False,
) -> str:
    mirror = '<g transform="scale(1 -1)">' if flip_y else ""
    mirror_end = "</g>" if flip_y else ""
    tx = f"{fmt_num(pos[0])} {fmt_num(pos[1])}"
    ra = fmt_num(angle_deg)
    rot_part = (
        f'<g transform="rotate({ra})">{mirror}{inner_svg}{mirror_end}</g>'
        if ra != "0"
        else f"{mirror}{inner_svg}{mirror_end}"
    )
    return f'<g transform="translate({tx})">{rot_part}</g>'


def _css_rules(style: dict[str, str]) -> list[tuple[frozenset[str], str]]:
    """Return CSS rules with literal hex fallbacks immediately before var(--ks-*, ...)."""
    s = {**DEFAULT_STYLE, **style}
    rules: list[tuple[frozenset[str], str]] = [
        (frozenset(), f".bg{{fill:{s['bg']};fill:var(--ks-bg,{s['bg']})}}"),
    ]
    for role in ("bg", "fg", "dim", "accent", "muted", "floor"):
        hx = s[role]
        rules.append(
            (frozenset({f"f-{role}"}), f".f-{role}{{fill:{hx};fill:var(--ks-{role},{hx})}}")
        )
        rules.append(
            (
                frozenset({f"s-{role}"}),
                f".s-{role}{{fill:none;stroke:{hx};stroke:var(--ks-{role},{hx})}}",
            )
        )
    rules.extend(
        [
            (
                frozenset({"floor"}),
                f".floor{{stroke:{s['floor']};stroke:var(--ks-floor,{s['floor']});"
                "stroke-width:2;stroke-linecap:round}",
            ),
            (frozenset({"shadow"}), ".shadow{fill:#07090D}"),
            (frozenset({"static-fallback"}), ".static-fallback{display:none}"),
            (
                frozenset({"static-fallback"}),
                "@media (prefers-reduced-motion:reduce){"
                ".anim-rig{display:none}.static-fallback{display:inline}}",
            ),
        ]
    )
    return rules


def _collect_classes(markup: str) -> set[str]:
    found: set[str] = set()
    for m in _CLASS_ATTR_RE.finditer(markup):
        found.update(m.group(1).split())
    return found


def _prune_css(style: dict[str, str], used_classes: set[str]) -> str:
    return "".join(rule for req, rule in _css_rules(style) if req <= used_classes)


def _render_effector_animated(
    effector: dict[str, object],
    frames: list[EvaluatedFrame],
    bone_id: str,
    bone_len: float,
    dur: str,
) -> tuple[str, set[str]]:
    """Render static or animated end-effector markup anchored at bone tip (bone_len, 0)."""
    states = [fr.effector_states[bone_id] for fr in frames]
    # Check if state or open_angle_deg varies across frames.
    unique_sigs = {(s.state, fmt_num(s.open_angle_deg)) for s in states}
    used: set[str] = set()
    tx = fmt_num(bone_len)

    if len(unique_sigs) == 1:
        eff_svg, eff_used = render_end_effector(
            effector,  # type: ignore[arg-type]
            state=states[0].state,
            open_angle_deg=states[0].open_angle_deg,
        )
        used |= eff_used
        return f'<g transform="translate({tx} 0)">{eff_svg}</g>', used

    # Animated claw open_angle_deg (constant state "claw").
    unique_states = {s.state for s in states}
    if unique_states == {"claw"}:
        from .shapes import fmt_num as _fn

        role = str(effector.get("role", "fg"))
        size = float(effector.get("size", 1.0))  # type: ignore[arg-type]
        s_cls = f"s-{role}"
        b_cls = f"f-{effector.get('bolt_role', 'accent')}"
        used |= {s_cls, b_cls}
        jaw_len = 9.0 * size
        upper_ds: list[str] = []
        lower_ds: list[str] = []
        for s in states:
            import math

            half = max(2.0, min(65.0, s.open_angle_deg))
            rad = math.radians(half)
            j1x = jaw_len * math.cos(rad)
            j1y = jaw_len * math.sin(rad)
            tip_x = j1x + 4.5 * size
            tip_y = j1y * 0.45
            upper_ds.append(f"M0 0L{_fn(j1x)} {_fn(-j1y)}L{_fn(tip_x)} {_fn(-tip_y)}")
            lower_ds.append(f"M0 0L{_fn(j1x)} {_fn(j1y)}L{_fn(tip_x)} {_fn(tip_y)}")
        sw = _fn(2.4 * size)
        parts = [f'<g transform="translate({tx} 0)">']
        for ds in (upper_ds, lower_ds):
            comp, kt = compress_smil_values(ds)
            if kt is not None:
                anim = (
                    f'<animate attributeName="d" values="{";".join(comp)}" '
                    f'keyTimes="{";".join(kt)}" calcMode="linear" dur="{dur}" repeatCount="indefinite"/>'
                )
            else:
                anim = (
                    f'<animate attributeName="d" values="{";".join(comp)}" '
                    f'dur="{dur}" repeatCount="indefinite"/>'
                )
            parts.append(
                f'<path class="{s_cls}" fill="none" stroke-width="{sw}" stroke-linecap="round" '
                f'stroke-linejoin="round" d="{ds[0]}">{anim}</path>'
            )
        parts.append(f'<circle class="{b_cls}" cx="0" cy="0" r="{_fn(2.0 * size)}"/></g>')
        return "".join(parts), used

    # Discrete state swap fallback using animated opacity across distinct states.
    parts = [f'<g transform="translate({tx} 0)">']
    ordered_states = sorted(unique_states)
    for st in ordered_states:
        eff_svg, eff_used = render_end_effector(effector, state=st)  # type: ignore[arg-type]
        used |= eff_used
        ops = ["1" if s.state == st else "0" for s in states]
        comp, kt = compress_smil_values(ops)
        if kt is not None:
            anim = (
                f'<animate attributeName="opacity" values="{";".join(comp)}" '
                f'keyTimes="{";".join(kt)}" calcMode="discrete" dur="{dur}" repeatCount="indefinite"/>'
            )
        else:
            anim = (
                f'<animate attributeName="opacity" values="{";".join(comp)}" '
                f'calcMode="discrete" dur="{dur}" repeatCount="indefinite"/>'
            )
        parts.append(f'<g opacity="{ops[0]}">{anim}{eff_svg}</g>')
    parts.append("</g>")
    return "".join(parts), used


def emit_svg(rig: Rig) -> str:
    """Compile a Rig into a deterministic, Safari-safe SMIL SVG string."""
    n = max(4, int(rig.samples))
    ts = [i / n for i in range(n + 1)]
    frames = [evaluate_rig(rig, t) for t in ts]
    peak_idx = max(0, min(len(frames) - 1, round(max(0.0, min(1.0, rig.static_t)) * n)))
    dur = _fmt_dur(rig.dur)

    vx, vy, vw, vh = rig.viewbox
    vb_str = f"{fmt_num(vx)} {fmt_num(vy)} {fmt_num(vw)} {fmt_num(vh)}"

    # Collect draw items sorted deterministically by (layer, kind_order, id).
    draw_items: list[tuple[int, int, str, str, str]] = []
    # Tuple: (layer, kind_order, id, anim_svg, static_item_spec_key)
    rendered_bones: dict[str, str] = {}
    rendered_props: dict[str, str] = {}
    used_classes: set[str] = set()

    any_clip_floor = rig.floor_y is not None and any(b.clip_floor for b in rig.bones)
    for bone in rig.bones:
        body_svg, body_used = render_shape(bone.shape, bone.length)
        used_classes |= body_used
        eff_svg = ""
        if bone.end_effector is not None:
            eff_svg, eff_used = _render_effector_animated(
                bone.end_effector, frames, bone.id, bone.length, dur
            )
            used_classes |= eff_used
        body_with_halo = body_svg
        if bone.halo > 0 and body_svg:
            sw = fmt_num(bone.halo)
            body_with_halo = (
                f'<g class="s-bg" stroke-width="{sw}" stroke-linejoin="round" '
                f'stroke-linecap="round">{body_svg}</g>{body_svg}'
            )
            used_classes.add("s-bg")
        inner = body_with_halo + eff_svg
        rendered_bones[bone.id] = body_with_halo
        positions = [fr.bone_pos[bone.id] for fr in frames]
        angles = [fr.bone_angle[bone.id] for fr in frames]
        anim_g = _format_nested_group(positions, angles, inner, dur, flip_y=bone.flip_y)
        if bone.clip_floor and any_clip_floor:
            anim_g = f'<g clip-path="url(#ks-floor)">{anim_g}</g>'
        draw_items.append((bone.layer, 0, bone.id, anim_g, "bone"))

    for prop in rig.props:
        prop_svg, prop_used = render_shape(prop.shape, prop.length)
        used_classes |= prop_used
        rendered_props[prop.id] = prop_svg
        positions = [fr.prop_pos[prop.id] for fr in frames]
        angles = [fr.prop_angle[prop.id] for fr in frames]
        anim_g = _format_nested_group(positions, angles, prop_svg, dur)
        draw_items.append((prop.layer, 1, prop.id, anim_g, "prop"))

    draw_items.sort(key=lambda item: (item[0], item[1], item[2]))

    anim_body = "".join(item[3] for item in draw_items)

    # Static fallback for prefers-reduced-motion: dimmed frame 0 + solid key pose.
    by_id = rig.bone_map()
    props_by_id = {p.id: p for p in rig.props}

    def _static_scene(fr: EvaluatedFrame) -> str:
        parts: list[tuple[int, int, str, str]] = []
        for bid, body_svg in rendered_bones.items():
            b = by_id[bid]
            eff_s = ""
            if b.end_effector is not None:
                st = fr.effector_states[bid]
                es, eu = render_end_effector(
                    b.end_effector, state=st.state, open_angle_deg=st.open_angle_deg
                )
                used_classes.update(eu)
                eff_s = f'<g transform="translate({fmt_num(b.length)} 0)">{es}</g>'
            g = _format_static_group(
                fr.bone_pos[bid], fr.bone_angle[bid], body_svg + eff_s, flip_y=b.flip_y
            )
            if b.clip_floor and any_clip_floor:
                g = f'<g clip-path="url(#ks-floor)">{g}</g>'
            parts.append((b.layer, 0, bid, g))
        for pid, prop_svg in rendered_props.items():
            p = props_by_id[pid]
            g = _format_static_group(fr.prop_pos[pid], fr.prop_angle[pid], prop_svg)
            parts.append((p.layer, 1, pid, g))
        parts.sort(key=lambda item: (item[0], item[1], item[2]))
        return "".join(item[3] for item in parts)

    floor_line = ""
    if rig.floor_y is not None:
        x1, x2 = rig.floor_x
        fy = fmt_num(rig.floor_y)
        floor_line = (
            f'<line class="floor" x1="{fmt_num(x1)}" y1="{fy}" x2="{fmt_num(x2)}" y2="{fy}"/>'
        )
        used_classes.add("floor")

    shadow_el = ""
    if rig.shadow is not None:
        scy = fmt_num(
            float(rig.shadow.get("y", rig.floor_y if rig.floor_y is not None else vy + vh - 20.0))
        )
        sry = fmt_num(float(rig.shadow.get("ry", 3.0)))
        cx_vals = [fmt_num(fr.shadow_state.get("cx", (vx + vw) * 0.5)) for fr in frames]
        rx_vals = [fmt_num(fr.shadow_state.get("rx", 24.0)) for fr in frames]
        op_vals = [fmt_num(fr.shadow_state.get("opacity", 0.55)) for fr in frames]
        s_anims = "".join(
            tag
            for tag in (
                format_animate_tag("cx", cx_vals, dur),
                format_animate_tag("rx", rx_vals, dur),
                format_animate_tag("opacity", op_vals, dur),
            )
            if tag
        )
        base_attrs = (
            f'class="shadow" cx="{cx_vals[0]}" cy="{scy}" '
            f'rx="{rx_vals[0]}" ry="{sry}" opacity="{op_vals[0]}"'
        )
        shadow_el = (
            f"<ellipse {base_attrs}>{s_anims}</ellipse>" if s_anims else f"<ellipse {base_attrs}/>"
        )
        used_classes.add("shadow")

    static_fallback = (
        '<g class="static-fallback">'
        f'<g opacity="0.28">{_static_scene(frames[0])}</g>'
        f"<g>{_static_scene(frames[peak_idx])}</g>"
        "</g>"
    )
    used_classes.add("static-fallback")
    used_classes |= _collect_classes(anim_body)

    css = _prune_css(rig.style, used_classes)
    title = _xml_escape(rig.name)
    bg_rect = f'<rect class="bg" x="{fmt_num(vx)}" y="{fmt_num(vy)}" width="{fmt_num(vw)}" height="{fmt_num(vh)}" rx="12"/>'

    defs_svg = ""
    if any_clip_floor and rig.floor_y is not None:
        clip_h = max(0.0, rig.floor_y - vy)
        defs_svg = (
            f'<defs><clipPath id="ks-floor">'
            f'<rect x="{fmt_num(vx)}" y="{fmt_num(vy)}" '
            f'width="{fmt_num(vw)}" height="{fmt_num(clip_h)}"/>'
            f"</clipPath></defs>"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb_str}" role="img" aria-label="{title}">'
        f"<title>{title}</title>"
        f"{defs_svg}"
        f"<style>{css}</style>"
        f"{bg_rect}"
        f"{floor_line}"
        f"{shadow_el}"
        f'<g class="anim-rig">{anim_body}</g>'
        f"{static_fallback}"
        "</svg>\n"
    )


def format_occlusion_cap(
    cls: str,
    polylines: list[list[tuple[float, float]]],
    opacities: list[float],
    dur: str,
) -> str:
    """Emit a compact opacity-animated SVG ``<path>`` overlay for dynamic z-order.

    Keeps fixed L/R bone DOM slots intact so SMIL never teleports mid-flight,
    while smoothly painting the foreground limb (or a dim grey tint on the
    occluded limb) during overlap windows. Returns ``""`` when all opacities
    are zero.
    """
    if not polylines or not opacities or len(polylines) != len(opacities):
        raise ValueError("polylines and opacities must be non-empty lists of equal length")
    op_vals = [fmt_num(max(0.0, min(1.0, float(o)))) for o in opacities]
    if all(v == "0" for v in op_vals):
        return ""
    d_vals = [
        "M " + " L ".join(f"{fmt_num(p[0])} {fmt_num(p[1])}" for p in pts)
        for pts in polylines
    ]
    d_anim = format_animate_tag("d", d_vals, dur)
    op_anim = format_animate_tag("opacity", op_vals, dur)
    inner = f"{d_anim}{op_anim}"
    attrs = f'class="{_xml_escape(cls)}" d="{d_vals[0]}" opacity="{op_vals[0]}"'
    return f"<path {attrs}>{inner}</path>" if inner else f"<path {attrs}/>"
