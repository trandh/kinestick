"""Pure-stdlib SVG contact-sheet filmstrip generator (zero rasterizer required).

Renders N evenly spaced key poses side-by-side in a single self-contained SVG
so humans and AI agents can visually inspect motion, contacts, and framing.
"""

from __future__ import annotations

from collections.abc import Sequence

from .emit_smil import _collect_classes, _format_static_group, _prune_css, _xml_escape
from .rig import Rig, evaluate_rig
from .shapes import fmt_num, render_end_effector, render_shape


def emit_contact_sheet_svg(
    rig: Rig,
    *,
    times: Sequence[float] = (0.0, 0.25, 0.5, 0.75),
    gap: float = 12.0,
) -> str:
    """Emit a horizontal SVG filmstrip showing static snapshots of `rig` at `times`."""
    vx, vy, vw, vh = rig.viewbox
    count = max(1, len(times))
    total_w = vw * count + gap * (count - 1)
    header_h = 22.0
    total_h = vh + header_h

    rendered_bones = {b.id: render_shape(b.shape, b.length) for b in rig.bones}
    rendered_props = {p.id: render_shape(p.shape, p.length) for p in rig.props}
    used_classes: set[str] = set()
    for _, c in rendered_bones.values():
        used_classes |= c
    for _, c in rendered_props.values():
        used_classes |= c

    any_clip_floor = rig.floor_y is not None and any(b.clip_floor for b in rig.bones)
    panels: list[str] = []
    for idx, t in enumerate(times):
        fr = evaluate_rig(rig, max(0.0, min(1.0, float(t))))
        ox = idx * (vw + gap)
        parts: list[tuple[int, int, str, str]] = []
        for b in rig.bones:
            body_svg, _ = rendered_bones[b.id]
            eff_s = ""
            if b.end_effector is not None:
                st = fr.effector_states[b.id]
                es, eu = render_end_effector(
                    b.end_effector, state=st.state, open_angle_deg=st.open_angle_deg
                )
                used_classes |= eu
                eff_s = f'<g transform="translate({fmt_num(b.length)} 0)">{es}</g>'
            g = _format_static_group(
                fr.bone_pos[b.id], fr.bone_angle[b.id], body_svg + eff_s, flip_y=b.flip_y
            )
            if b.clip_floor and any_clip_floor:
                g = f'<g clip-path="url(#ks-floor)">{g}</g>'
            parts.append((b.layer, 0, b.id, g))
        for p in rig.props:
            prop_svg, _ = rendered_props[p.id]
            g = _format_static_group(fr.prop_pos[p.id], fr.prop_angle[p.id], prop_svg)
            parts.append((p.layer, 1, p.id, g))
        parts.sort(key=lambda item: (item[0], item[1], item[2]))
        scene = "".join(item[3] for item in parts)
        used_classes |= _collect_classes(scene)

        floor_svg = ""
        if rig.floor_y is not None:
            x1, x2 = rig.floor_x
            fy = fmt_num(rig.floor_y)
            floor_svg = (
                f'<line class="floor" x1="{fmt_num(x1)}" y1="{fy}" x2="{fmt_num(x2)}" y2="{fy}"/>'
            )
            used_classes.add("floor")

        label = f"t={t:.2f}"
        panels.append(
            f'<g transform="translate({fmt_num(ox)} {fmt_num(header_h)})">'
            f'<text x="{fmt_num(vw * 0.5)}" y="-7" text-anchor="middle" '
            f'fill="{rig.style.get("dim", "#7C8594")}" font-family="monospace" font-size="11">'
            f"{label}</text>"
            f'<rect class="bg" x="{fmt_num(vx)}" y="{fmt_num(vy)}" '
            f'width="{fmt_num(vw)}" height="{fmt_num(vh)}" rx="10"/>'
            f"{floor_svg}{scene}</g>"
        )

    defs_svg = ""
    if any_clip_floor and rig.floor_y is not None:
        clip_h = max(0.0, rig.floor_y - vy)
        defs_svg = (
            f'<defs><clipPath id="ks-floor">'
            f'<rect x="{fmt_num(vx)}" y="{fmt_num(vy)}" '
            f'width="{fmt_num(vw)}" height="{fmt_num(clip_h)}"/>'
            f"</clipPath></defs>"
        )

    css = _prune_css(rig.style, used_classes)
    title = _xml_escape(f"{rig.name} contact sheet")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {fmt_num(total_w)} {fmt_num(total_h)}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{defs_svg}<style>{css}</style>"
        f"{''.join(panels)}</svg>\n"
    )
