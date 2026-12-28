"""Composable rigid bone shape descriptors authored in local (0, 0) -> (L, 0) bone space.

Pure stdlib only. Supports primitives (stroke, capsule, tapered, rect, truss, circle,
wedge, polygon, path), recursive group composition, and terminal end effectors
(open, flat, grip, claw).
"""

from __future__ import annotations

import math
from typing import Any

STYLE_ROLES: frozenset[str] = frozenset({"fg", "dim", "accent", "muted", "bg", "floor"})

SHAPE_TYPES: frozenset[str] = frozenset(
    {
        "stroke",
        "capsule",
        "tapered",
        "rect",
        "truss",
        "circle",
        "wedge",
        "arc",
        "polygon",
        "path",
        "group",
    }
)

EFFECTOR_TYPES: frozenset[str] = frozenset({"open", "flat", "grip", "claw"})


def fmt_num(x: float) -> str:
    """Format a coordinate to 1 decimal place, stripping trailing .0 and normalizing -0."""
    s = f"{float(x):.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return "0" if s == "-0" else s


def fmt_opacity(x: float) -> str:
    """Format an opacity compactly to at most 2 decimals, normalizing -0 to 0."""
    s = f"{float(x):.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _xml_attr(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
    )


def _style_attrs(
    shape: dict[str, Any],
    *,
    default_role: str = "fg",
    default_mode: str = "fill",
    default_stroke_width: float | None = None,
) -> tuple[str, set[str]]:
    """Build SVG class/presentation attributes and track CSS classes used."""
    role = shape.get("role", default_role)
    explicit_fill = shape.get("fill")
    explicit_stroke = shape.get("stroke")
    stroke_width = shape.get("stroke_width", default_stroke_width)
    opacity = shape.get("opacity")
    extra_cls = shape.get("class")

    classes: list[str] = []
    attrs: list[str] = []

    if default_mode == "stroke":
        if explicit_stroke is not None:
            attrs.append(f'stroke="{_xml_attr(str(explicit_stroke))}"')
            if explicit_fill is not None:
                attrs.append(f'fill="{_xml_attr(str(explicit_fill))}"')
            else:
                attrs.append('fill="none"')
        else:
            classes.append(f"s-{role}")
            if explicit_fill is not None:
                attrs.append(f'fill="{_xml_attr(str(explicit_fill))}"')
        attrs.append('stroke-linecap="round"')
        attrs.append('stroke-linejoin="round"')
    else:
        if explicit_fill is not None:
            attrs.append(f'fill="{_xml_attr(str(explicit_fill))}"')
        else:
            classes.append(f"f-{role}")
        if explicit_stroke is not None:
            attrs.append(f'stroke="{_xml_attr(str(explicit_stroke))}"')
        elif stroke_width is not None and float(stroke_width) > 0:
            classes.append(f"s-{role}")

    if stroke_width is not None:
        attrs.append(f'stroke-width="{fmt_num(float(stroke_width))}"')
    if opacity is not None:
        attrs.append(f'opacity="{fmt_opacity(float(opacity))}"')
    if extra_cls:
        classes.extend(str(extra_cls).split())

    used = set(classes)
    cls_attr = f'class="{" ".join(classes)}" ' if classes else ""
    return cls_attr + " ".join(attrs), used


def _wrap_local_transform(inner: str, shape: dict[str, Any]) -> str:
    """Wrap markup with optional local translate/rotate/flip_y transforms."""
    transforms: list[str] = []
    offset = shape.get("offset")
    if offset is not None:
        ox, oy = float(offset[0]), float(offset[1])
        if abs(ox) > 1e-6 or abs(oy) > 1e-6:
            transforms.append(f"translate({fmt_num(ox)} {fmt_num(oy)})")
    rot = shape.get("rotate")
    if rot is not None and abs(float(rot)) > 1e-6:
        transforms.append(f"rotate({fmt_num(float(rot))})")
    if shape.get("flip_y"):
        transforms.append("scale(1 -1)")
    if not transforms:
        return inner
    return f'<g transform="{" ".join(transforms)}">{inner}</g>'


def _render_primitive(shape: dict[str, Any], length: float) -> tuple[str, set[str]]:
    """Render a single shape dict in local bone space (0, 0) -> (length, 0)."""
    stype = shape["type"]
    L = float(length)
    used: set[str] = set()

    if stype == "stroke":
        x0 = float(shape.get("x0", 0.0))
        y0 = float(shape.get("y0", 0.0))
        x1 = float(shape.get("x1", L))
        y1 = float(shape.get("y1", 0.0))
        width = float(shape.get("width", shape.get("stroke_width", 4.5)))
        attr, c = _style_attrs(shape, default_mode="stroke", default_stroke_width=width)
        used |= c
        el = (
            f'<line {attr} x1="{fmt_num(x0)}" y1="{fmt_num(y0)}" '
            f'x2="{fmt_num(x1)}" y2="{fmt_num(y1)}"/>'
        )
        return _wrap_local_transform(el, shape), used

    if stype == "capsule":
        w = float(shape.get("width", 8.0))
        r = w * 0.5
        pad = float(shape.get("pad", r))
        attr, c = _style_attrs(shape, default_mode="fill")
        used |= c
        el = (
            f'<rect {attr} x="{fmt_num(-pad)}" y="{fmt_num(-r)}" '
            f'width="{fmt_num(L + pad * 2.0)}" height="{fmt_num(w)}" rx="{fmt_num(r)}"/>'
        )
        return _wrap_local_transform(el, shape), used

    if stype == "tapered":
        w0 = float(shape.get("w0", 9.0))
        w1 = float(shape.get("w1", 6.0))
        bulge = float(shape.get("bulge", 0.0))
        r0 = w0 * 0.5
        r1 = w1 * 0.5
        c_top = max(r0, r1) * 0.92 + bulge
        c_bot = max(r0, r1) * 0.92 + bulge
        if abs(bulge) < 1e-6:
            c_top = (r0 + r1) * 0.5
            c_bot = (r0 + r1) * 0.5
        d = (
            f"M0 {fmt_num(-r0)}"
            f"C{fmt_num(L * 0.32)} {fmt_num(-c_top)} "
            f"{fmt_num(L * 0.68)} {fmt_num(-r1)} {fmt_num(L)} {fmt_num(-r1)}"
            f"C{fmt_num(L + r1)} {fmt_num(-r1)} {fmt_num(L + r1)} {fmt_num(r1)} {fmt_num(L)} {fmt_num(r1)}"
            f"C{fmt_num(L * 0.68)} {fmt_num(r1)} "
            f"{fmt_num(L * 0.32)} {fmt_num(c_bot)} 0 {fmt_num(r0)}"
            f"C{fmt_num(-r0)} {fmt_num(r0)} {fmt_num(-r0)} {fmt_num(-r0)} 0 {fmt_num(-r0)}Z"
        )
        attr, c = _style_attrs(shape, default_mode="fill")
        used |= c
        el = f'<path {attr} d="{d}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "rect":
        x = float(shape.get("x", 0.0))
        y = float(shape.get("y", -float(shape.get("height", 8.0)) * 0.5))
        w = float(shape.get("width", L))
        h = float(shape.get("height", 8.0))
        rx = float(shape.get("rx", 0.0))
        attr, c = _style_attrs(shape, default_mode="fill")
        used |= c
        rx_attr = f' rx="{fmt_num(rx)}"' if rx > 0 else ""
        el = (
            f'<rect {attr} x="{fmt_num(x)}" y="{fmt_num(y)}" '
            f'width="{fmt_num(w)}" height="{fmt_num(h)}"{rx_attr}/>'
        )
        return _wrap_local_transform(el, shape), used

    if stype == "truss":
        w = float(shape.get("width", 10.0))
        r = w * 0.5
        bays = max(1, int(shape.get("bays", 3)))
        stroke_w = float(shape.get("stroke_width", 1.8))
        bolt_r = float(shape.get("bolt_r", 2.2))
        show_bolts = bool(shape.get("bolts", True))
        show_diagonals = bool(shape.get("diagonals", True))
        role = shape.get("role", "fg")
        bolt_role = shape.get("bolt_role", "accent")
        parts: list[str] = []

        # Outer beam frame
        frame_cls = f"s-{role}"
        used.add(frame_cls)
        parts.append(
            f'<rect class="{frame_cls}" fill="none" stroke-width="{fmt_num(stroke_w)}" '
            f'stroke-linejoin="round" x="0" y="{fmt_num(-r)}" '
            f'width="{fmt_num(L)}" height="{fmt_num(w)}" rx="{fmt_num(min(2.0, r * 0.4))}"/>'
        )
        # Optional internal zig-zag cross-bars
        if show_diagonals and L > 2.0:
            bay_len = L / bays
            d_parts: list[str] = []
            for i in range(bays):
                x0 = i * bay_len
                x1 = (i + 1) * bay_len
                y0 = -r if i % 2 == 0 else r
                y1 = r if i % 2 == 0 else -r
                d_parts.append(f"M{fmt_num(x0)} {fmt_num(y0)}L{fmt_num(x1)} {fmt_num(y1)}")
                if i > 0:
                    d_parts.append(f"M{fmt_num(x0)} {fmt_num(-r)}L{fmt_num(x0)} {fmt_num(r)}")
            strut_cls = f"s-{shape.get('strut_role', 'dim')}"
            used.add(strut_cls)
            parts.append(
                f'<path class="{strut_cls}" fill="none" '
                f'stroke-width="{fmt_num(max(0.8, stroke_w * 0.65))}" '
                f'stroke-linecap="round" d="{"".join(d_parts)}"/>'
            )
        # Optional pivot bolts at proximal (0,0) and distal (L,0)
        if show_bolts:
            bg_cls = "f-bg"
            bolt_cls = f"f-{bolt_role}"
            ring_cls = f"s-{role}"
            used |= {bg_cls, bolt_cls, ring_cls}
            for bx in (0.0, L):
                parts.append(
                    f'<circle class="{bg_cls} {ring_cls}" stroke-width="{fmt_num(stroke_w * 0.8)}" '
                    f'cx="{fmt_num(bx)}" cy="0" r="{fmt_num(bolt_r + 1.2)}"/>'
                )
                parts.append(
                    f'<circle class="{bolt_cls}" cx="{fmt_num(bx)}" cy="0" r="{fmt_num(bolt_r)}"/>'
                )
        return _wrap_local_transform("".join(parts), shape), used

    if stype == "circle":
        cx = float(shape.get("cx", 0.0))
        cy = float(shape.get("cy", 0.0))
        r = float(shape.get("r", 4.0))
        attr, c = _style_attrs(shape, default_mode="fill")
        used |= c
        el = f'<circle {attr} cx="{fmt_num(cx)}" cy="{fmt_num(cy)}" r="{fmt_num(r)}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "wedge":
        # Cone/shade/directional wedge starting at (x0, y0) widening along +x.
        x0 = float(shape.get("x0", 0.0))
        y0 = float(shape.get("y0", 0.0))
        length_w = float(shape.get("length", L))
        half_deg = float(shape.get("angle_deg", 25.0))
        start_w = float(shape.get("start_width", 0.0))
        end_y = math.tan(math.radians(max(1.0, min(80.0, half_deg)))) * length_w + start_w * 0.5
        s_r = start_w * 0.5
        x1 = x0 + length_w
        pts = (
            f"{fmt_num(x0)},{fmt_num(y0 - s_r)} "
            f"{fmt_num(x1)},{fmt_num(y0 - end_y)} "
            f"{fmt_num(x1)},{fmt_num(y0 + end_y)} "
            f"{fmt_num(x0)},{fmt_num(y0 + s_r)}"
        )
        attr, c = _style_attrs(shape, default_role="accent", default_mode="fill")
        used |= c
        el = f'<polygon {attr} points="{pts}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "arc":
        cx = float(shape.get("cx", 0.0))
        cy = float(shape.get("cy", 0.0))
        r = float(shape.get("r", 12.0))
        start_deg = float(shape.get("start_deg", -45.0))
        end_deg = float(shape.get("end_deg", 45.0))
        stroke_w = float(shape.get("stroke_width", 2.0))
        s_rad = math.radians(start_deg)
        e_rad = math.radians(end_deg)
        p0x, p0y = cx + r * math.cos(s_rad), cy + r * math.sin(s_rad)
        p1x, p1y = cx + r * math.cos(e_rad), cy + r * math.sin(e_rad)
        delta = end_deg - start_deg
        large_arc = 1 if abs(delta) > 180.0 else 0
        sweep = 1 if delta >= 0.0 else 0
        d = (
            f"M{fmt_num(p0x)} {fmt_num(p0y)}"
            f"A{fmt_num(r)} {fmt_num(r)} 0 {large_arc} {sweep} "
            f"{fmt_num(p1x)} {fmt_num(p1y)}"
        )
        if shape.get("arrow_head", True):
            tang = e_rad + (math.pi * 0.5 if delta >= 0.0 else -math.pi * 0.5)
            head_len = float(shape.get("head_len", 4.5))
            a1 = tang + math.radians(145.0)
            a2 = tang - math.radians(145.0)
            h1x, h1y = p1x + head_len * math.cos(a1), p1y + head_len * math.sin(a1)
            h2x, h2y = p1x + head_len * math.cos(a2), p1y + head_len * math.sin(a2)
            d += (
                f"M{fmt_num(h1x)} {fmt_num(h1y)}"
                f"L{fmt_num(p1x)} {fmt_num(p1y)}"
                f"L{fmt_num(h2x)} {fmt_num(h2y)}"
            )
        attr, c = _style_attrs(
            shape, default_role="dim", default_mode="stroke", default_stroke_width=stroke_w
        )
        used |= c
        dash = ' stroke-dasharray="3.5 3.5"' if shape.get("dashed", True) else ""
        el = f'<path {attr}{dash} d="{d}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "polygon":
        raw_pts = shape.get("points", [])
        pts = " ".join(f"{fmt_num(float(p[0]))},{fmt_num(float(p[1]))}" for p in raw_pts)
        attr, c = _style_attrs(shape, default_mode="fill")
        used |= c
        el = f'<polygon {attr} points="{pts}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "path":
        d = str(shape["d"])
        mode = "stroke" if shape.get("stroke_only") else "fill"
        attr, c = _style_attrs(shape, default_mode=mode)
        used |= c
        el = f'<path {attr} d="{_xml_attr(d)}"/>'
        return _wrap_local_transform(el, shape), used

    if stype == "group":
        children = shape.get("children", [])
        parts = []
        for child in children:
            c_svg, c_used = render_shape(child, L)
            parts.append(c_svg)
            used |= c_used
        op = shape.get("opacity")
        inner = "".join(parts)
        if op is not None:
            inner = f'<g opacity="{fmt_opacity(float(op))}">{inner}</g>'
        return _wrap_local_transform(inner, shape), used

    raise ValueError(f"Unsupported shape type: '{stype}'")


def render_shape(shape: dict[str, Any] | None, length: float) -> tuple[str, set[str]]:
    """Render a bone shape descriptor in local bone space (0, 0) -> (length, 0)."""
    if shape is None:
        return "", set()
    return _render_primitive(shape, length)


def render_end_effector(
    effector: dict[str, Any],
    *,
    state: str | None = None,
    open_angle_deg: float | None = None,
) -> tuple[str, set[str]]:
    """Render a terminal end effector anchored at local (0, 0) extending along +x."""
    etype = state if state is not None else str(effector.get("type", "open"))
    if etype not in EFFECTOR_TYPES:
        raise ValueError(f"Unsupported end_effector type: '{etype}'")
    role = str(effector.get("role", "fg"))
    size = float(effector.get("size", 1.0))
    angle = (
        float(open_angle_deg)
        if open_angle_deg is not None
        else float(effector.get("open_angle_deg", 28.0))
    )
    used: set[str] = set()

    if etype == "open":
        cls = f"f-{role}"
        used.add(cls)
        d = (
            f"M0 {fmt_num(-2.2 * size)}"
            f"C{fmt_num(2.6 * size)} {fmt_num(-2.1 * size)} "
            f"{fmt_num(5.4 * size)} {fmt_num(-1.2 * size)} {fmt_num(5.8 * size)} 0"
            f"C{fmt_num(5.4 * size)} {fmt_num(1.2 * size)} "
            f"{fmt_num(2.6 * size)} {fmt_num(2.1 * size)} 0 {fmt_num(2.2 * size)}"
            f"C{fmt_num(-1.6 * size)} {fmt_num(2.2 * size)} "
            f"{fmt_num(-1.6 * size)} {fmt_num(-2.2 * size)} 0 {fmt_num(-2.2 * size)}Z"
        )
        return f'<path class="{cls}" d="{d}"/>', used

    if etype == "flat":
        # 90-degree surface-press palm aligned perpendicular to bone axis.
        cls = f"f-{role}"
        used.add(cls)
        el = (
            f'<rect class="{cls}" x="{fmt_num(-1.2 * size)}" y="{fmt_num(-5.4 * size)}" '
            f'width="{fmt_num(3.4 * size)}" height="{fmt_num(10.8 * size)}" rx="{fmt_num(1.5 * size)}"/>'
        )
        return el, used

    if etype == "grip":
        # Rounded closed fist / handle wrap.
        cls = f"f-{role}"
        accent_cls = "f-bg"
        used |= {cls, accent_cls}
        el = (
            f'<circle class="{cls}" cx="{fmt_num(2.4 * size)}" cy="0" r="{fmt_num(3.6 * size)}"/>'
            f'<circle class="{accent_cls}" cx="{fmt_num(2.4 * size)}" cy="0" r="{fmt_num(1.2 * size)}"/>'
        )
        return el, used

    # claw: 2-jaw mechanical gripper with configurable open_angle_deg.
    s_cls = f"s-{role}"
    b_cls = f"f-{effector.get('bolt_role', 'accent')}"
    used |= {s_cls, b_cls}
    jaw_len = 9.0 * size
    half = max(2.0, min(65.0, angle))
    rad = math.radians(half)
    j1x = jaw_len * math.cos(rad)
    j1y = jaw_len * math.sin(rad)
    tip_x = j1x + 4.5 * size
    tip_y = j1y * 0.45
    upper_d = f"M0 0L{fmt_num(j1x)} {fmt_num(-j1y)}L{fmt_num(tip_x)} {fmt_num(-tip_y)}"
    lower_d = f"M0 0L{fmt_num(j1x)} {fmt_num(j1y)}L{fmt_num(tip_x)} {fmt_num(tip_y)}"
    sw = fmt_num(2.4 * size)
    markup = (
        f'<path class="{s_cls}" fill="none" stroke-width="{sw}" stroke-linecap="round" '
        f'stroke-linejoin="round" d="{upper_d}"/>'
        f'<path class="{s_cls}" fill="none" stroke-width="{sw}" stroke-linecap="round" '
        f'stroke-linejoin="round" d="{lower_d}"/>'
        f'<circle class="{b_cls}" cx="0" cy="0" r="{fmt_num(2.0 * size)}"/>'
    )
    return markup, used


def shape_bottom_offset(shape: dict[str, Any] | None) -> tuple[float, float]:
    """Return conservative (proximal, distal) local +y bottom offsets for floor checks."""
    if not shape:
        return (0.0, 0.0)
    stype = shape.get("type")
    if stype in ("capsule", "stroke", "truss"):
        r = float(shape.get("width", 8.0 if stype == "capsule" else 4.5)) * 0.5
        return (r, r)
    if stype == "tapered":
        return (float(shape.get("w0", 9.0)) * 0.5, float(shape.get("w1", 6.0)) * 0.5)
    if stype == "rect":
        h = float(shape.get("height", 8.0))
        y = float(shape.get("y", -h * 0.5))
        bottom = max(0.0, y + h)
        return (bottom, bottom)
    if stype == "circle":
        cy = float(shape.get("cy", 0.0))
        r = float(shape.get("r", 4.0))
        bottom = max(0.0, cy + r)
        return (bottom, bottom)
    if stype == "group":
        p_max, d_max = 0.0, 0.0
        for child in shape.get("children", []):
            cp, cd = shape_bottom_offset(child)
            p_max = max(p_max, cp)
            d_max = max(d_max, cd)
        return (p_max, d_max)
    return (0.0, 0.0)


def effector_tip_offset(effector: dict[str, Any] | None, state: str | None = None) -> float:
    """Return local +x reach of an end effector from its bone's distal joint."""
    if not effector:
        return 0.0
    etype = state if state is not None else str(effector.get("type", "open"))
    size = float(effector.get("size", 1.0))
    if etype == "open":
        return 5.8 * size
    if etype == "flat":
        return 2.2 * size
    if etype == "grip":
        return 6.0 * size
    if etype == "claw":
        return 12.5 * size
    return 0.0
