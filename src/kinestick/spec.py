"""Strict zero-dependency JSON spec loader, shape-gate validator, and Rig converter.

No silent coercion: rejects unknown keys, wrong types (including bool-as-int/float),
invalid enums, out-of-range numbers, missing bone/prop references, and parent cycles.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .kinematics import EASING_FUNCS
from .rig import DEFAULT_STYLE, Bone, Prop, Rig, Track
from .shapes import EFFECTOR_TYPES, STYLE_ROLES

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?$")

_TOP_KEYS = frozenset(
    {
        "name",
        "description",
        "viewbox",
        "dur",
        "samples",
        "static_t",
        "floor_y",
        "floor_x",
        "shadow",
        "style",
        "bones",
        "props",
        "tracks",
    }
)
_BONE_KEYS = frozenset(
    {
        "id",
        "parent",
        "parent_attach",
        "length",
        "origin",
        "angle",
        "angle_space",
        "angle_limits",
        "layer",
        "flip_y",
        "clip_floor",
        "halo",
        "mirror_of",
        "shape",
        "end_effector",
    }
)
_SHADOW_KEYS = frozenset({"cx", "y", "rx", "ry", "opacity"})
_PROP_KEYS = frozenset({"id", "shape", "pos", "angle", "layer", "length"})
_EFFECTOR_KEYS = frozenset({"type", "role", "bolt_role", "size", "open_angle_deg"})
_COMMON_SHAPE_KEYS = frozenset(
    {
        "type",
        "role",
        "fill",
        "stroke",
        "stroke_width",
        "opacity",
        "class",
        "offset",
        "rotate",
        "flip_y",
    }
)
_SHAPE_EXTRA_KEYS: dict[str, frozenset[str]] = {
    "stroke": frozenset({"x0", "y0", "x1", "y1", "width"}),
    "capsule": frozenset({"width", "pad"}),
    "tapered": frozenset({"w0", "w1", "bulge"}),
    "rect": frozenset({"x", "y", "width", "height", "rx"}),
    "truss": frozenset(
        {"width", "bays", "bolts", "diagonals", "bolt_r", "bolt_role", "strut_role"}
    ),
    "circle": frozenset({"cx", "cy", "r"}),
    "wedge": frozenset({"x0", "y0", "length", "angle_deg", "start_width"}),
    "arc": frozenset(
        {"cx", "cy", "r", "start_deg", "end_deg", "arrow_head", "head_len", "dashed"}
    ),
    "polygon": frozenset({"points"}),
    "path": frozenset({"d", "stroke_only"}),
    "group": frozenset({"children"}),
}


class SpecError(ValueError):
    """Raised when a declarative kinestick JSON spec fails strict shape validation."""

    def __init__(self, message: str, *, path: str = "$", code: str = "SPEC_INVALID") -> None:
        super().__init__(message)
        self.path = path
        self.code = code
        self.detail = message

    def to_diagnostic(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": "error",
            "bone": None,
            "t": None,
            "detail": f"{self.path}: {self.detail}",
            "hint": "Inspect `kinestick schema` for allowed keys, types, and ranges.",
        }


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _is_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _check_keys(obj: dict[str, Any], allowed: frozenset[str], path: str) -> None:
    unknown = sorted(set(obj.keys()) - allowed)
    if unknown:
        raise SpecError(
            f"Unknown field(s): {', '.join(unknown)}",
            path=path,
            code="UNKNOWN_FIELD",
        )


def _check_vec2(val: Any, path: str) -> tuple[float, float]:
    if (
        not isinstance(val, list)
        or len(val) != 2
        or not _is_number(val[0])
        or not _is_number(val[1])
    ):
        raise SpecError("Expected [x, y] array of two finite numbers", path=path, code="BAD_TYPE")
    return (float(val[0]), float(val[1]))


def _check_role(val: Any, path: str) -> str:
    if not isinstance(val, str) or val not in STYLE_ROLES:
        raise SpecError(f"Invalid role '{val}'. Expected one of {sorted(STYLE_ROLES)}", path=path)
    return val


def _check_easing(val: Any, path: str) -> str:
    if not isinstance(val, str) or val not in EASING_FUNCS:
        raise SpecError(
            f"Invalid easing '{val}'. Expected one of {sorted(EASING_FUNCS)}", path=path
        )
    return val


def _validate_shape(shape: Any, path: str) -> None:
    if not isinstance(shape, dict):
        raise SpecError("Shape must be an object", path=path, code="BAD_TYPE")
    stype = shape.get("type")
    if not isinstance(stype, str) or stype not in _SHAPE_EXTRA_KEYS:
        raise SpecError(
            f"Invalid shape type '{stype}'. Expected one of {sorted(_SHAPE_EXTRA_KEYS)}",
            path=f"{path}.type",
        )
    allowed = _COMMON_SHAPE_KEYS | _SHAPE_EXTRA_KEYS[stype]
    if stype == "group":
        allowed = allowed - frozenset({"fill", "stroke", "stroke_width"})
    _check_keys(shape, allowed, path)

    if "role" in shape:
        _check_role(shape["role"], f"{path}.role")
    if "opacity" in shape and (
        not _is_number(shape["opacity"]) or not (0.0 <= float(shape["opacity"]) <= 1.0)
    ):
        raise SpecError("opacity must be a number in [0, 1]", path=f"{path}.opacity")
    if "stroke_width" in shape and (
        not _is_number(shape["stroke_width"]) or float(shape["stroke_width"]) < 0.0
    ):
        raise SpecError("stroke_width must be >= 0", path=f"{path}.stroke_width")
    if "offset" in shape:
        _check_vec2(shape["offset"], f"{path}.offset")
    if "rotate" in shape and not _is_number(shape["rotate"]):
        raise SpecError("rotate must be a number", path=f"{path}.rotate")
    if "flip_y" in shape and not isinstance(shape["flip_y"], bool):
        raise SpecError("flip_y must be a boolean", path=f"{path}.flip_y")
    for k in ("fill", "stroke", "class"):
        if k in shape and not isinstance(shape[k], str):
            raise SpecError(f"{k} must be a string", path=f"{path}.{k}")

    if stype == "stroke":
        for k in ("x0", "y0", "x1", "y1"):
            if k in shape and not _is_number(shape[k]):
                raise SpecError(f"{k} must be a finite number", path=f"{path}.{k}")
        if "width" in shape and (not _is_number(shape["width"]) or float(shape["width"]) <= 0):
            raise SpecError("width must be > 0", path=f"{path}.width")
    elif stype == "capsule":
        if "width" in shape and (not _is_number(shape["width"]) or float(shape["width"]) <= 0):
            raise SpecError("width must be > 0", path=f"{path}.width")
        if "pad" in shape and (not _is_number(shape["pad"]) or float(shape["pad"]) < 0):
            raise SpecError("pad must be >= 0", path=f"{path}.pad")
    elif stype == "tapered":
        for k in ("w0", "w1"):
            if k in shape and (not _is_number(shape[k]) or float(shape[k]) <= 0):
                raise SpecError(f"{k} must be > 0", path=f"{path}.{k}")
        if "bulge" in shape and not _is_number(shape["bulge"]):
            raise SpecError("bulge must be a finite number", path=f"{path}.bulge")
    elif stype == "rect":
        for k in ("x", "y"):
            if k in shape and not _is_number(shape[k]):
                raise SpecError(f"{k} must be a finite number", path=f"{path}.{k}")
        for k in ("width", "height"):
            if k in shape and (not _is_number(shape[k]) or float(shape[k]) <= 0):
                raise SpecError(f"{k} must be > 0", path=f"{path}.{k}")
        if "rx" in shape and (not _is_number(shape["rx"]) or float(shape["rx"]) < 0):
            raise SpecError("rx must be >= 0", path=f"{path}.rx")
    elif stype == "truss":
        if "width" in shape and (not _is_number(shape["width"]) or float(shape["width"]) <= 0):
            raise SpecError("width must be > 0", path=f"{path}.width")
        if "bays" in shape and (not _is_int(shape["bays"]) or not (1 <= shape["bays"] <= 16)):
            raise SpecError("bays must be an integer in [1, 16]", path=f"{path}.bays")
        for k in ("bolts", "diagonals"):
            if k in shape and not isinstance(shape[k], bool):
                raise SpecError(f"{k} must be a boolean", path=f"{path}.{k}")
        if "bolt_r" in shape and (not _is_number(shape["bolt_r"]) or float(shape["bolt_r"]) <= 0):
            raise SpecError("bolt_r must be > 0", path=f"{path}.bolt_r")
        for k in ("bolt_role", "strut_role"):
            if k in shape:
                _check_role(shape[k], f"{path}.{k}")
    elif stype == "circle":
        for k in ("cx", "cy"):
            if k in shape and not _is_number(shape[k]):
                raise SpecError(f"{k} must be a finite number", path=f"{path}.{k}")
        if "r" in shape and (not _is_number(shape["r"]) or float(shape["r"]) <= 0):
            raise SpecError("r must be > 0", path=f"{path}.r")
    elif stype == "wedge":
        for k in ("x0", "y0"):
            if k in shape and not _is_number(shape[k]):
                raise SpecError(f"{k} must be a finite number", path=f"{path}.{k}")
        if "length" in shape and (not _is_number(shape["length"]) or float(shape["length"]) <= 0):
            raise SpecError("length must be > 0", path=f"{path}.length")
        if "angle_deg" in shape and (
            not _is_number(shape["angle_deg"]) or not (1.0 <= float(shape["angle_deg"]) <= 80.0)
        ):
            raise SpecError("angle_deg must be in [1, 80]", path=f"{path}.angle_deg")
        if "start_width" in shape and (
            not _is_number(shape["start_width"]) or float(shape["start_width"]) < 0
        ):
            raise SpecError("start_width must be >= 0", path=f"{path}.start_width")
    elif stype == "polygon":
        pts = shape.get("points")
        if not isinstance(pts, list) or len(pts) < 3:
            raise SpecError(
                "polygon requires points array with at least 3 vertices", path=f"{path}.points"
            )
        for idx, pt in enumerate(pts):
            _check_vec2(pt, f"{path}.points[{idx}]")
    elif stype == "path":
        if not isinstance(shape.get("d"), str) or not shape["d"].strip():
            raise SpecError("path requires non-empty string 'd'", path=f"{path}.d")
        if "stroke_only" in shape and not isinstance(shape["stroke_only"], bool):
            raise SpecError("stroke_only must be a boolean", path=f"{path}.stroke_only")
    elif stype == "group":
        children = shape.get("children")
        if not isinstance(children, list) or len(children) < 1:
            raise SpecError("group requires non-empty 'children' array", path=f"{path}.children")
        for idx, child in enumerate(children):
            _validate_shape(child, f"{path}.children[{idx}]")


def _validate_effector(eff: Any, path: str) -> None:
    if not isinstance(eff, dict):
        raise SpecError("end_effector must be an object", path=path, code="BAD_TYPE")
    _check_keys(eff, _EFFECTOR_KEYS, path)
    etype = eff.get("type")
    if not isinstance(etype, str) or etype not in EFFECTOR_TYPES:
        raise SpecError(
            f"Invalid end_effector type '{etype}'. Expected one of {sorted(EFFECTOR_TYPES)}",
            path=f"{path}.type",
        )
    for k in ("role", "bolt_role"):
        if k in eff:
            _check_role(eff[k], f"{path}.{k}")
    if "size" in eff and (not _is_number(eff["size"]) or not (0.0 < float(eff["size"]) <= 5.0)):
        raise SpecError("size must be in (0, 5]", path=f"{path}.size")
    if "open_angle_deg" in eff and (
        not _is_number(eff["open_angle_deg"]) or not (2.0 <= float(eff["open_angle_deg"]) <= 65.0)
    ):
        raise SpecError("open_angle_deg must be in [2, 65]", path=f"{path}.open_angle_deg")


def validate_spec(data: Any) -> dict[str, Any]:
    """Validate a parsed JSON spec dict against strict kinestick rules (no coercion)."""
    if not isinstance(data, dict):
        raise SpecError("Top-level spec must be a JSON object", path="$", code="BAD_TYPE")
    _check_keys(data, _TOP_KEYS, "$")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SpecError("name must be a non-empty string", path="$.name")
    if "description" in data and not isinstance(data["description"], str):
        raise SpecError("description must be a string", path="$.description")

    if "viewbox" in data:
        vb = data["viewbox"]
        if not isinstance(vb, list) or len(vb) != 4 or not all(_is_number(v) for v in vb):
            raise SpecError("viewbox must be [min_x, min_y, width, height]", path="$.viewbox")
        if float(vb[2]) <= 0 or float(vb[3]) <= 0:
            raise SpecError("viewbox width and height must be > 0", path="$.viewbox")

    if "dur" in data and (not _is_number(data["dur"]) or not (0.0 < float(data["dur"]) <= 60.0)):
        raise SpecError("dur must be a number in (0, 60]", path="$.dur")
    if "samples" in data and (not _is_int(data["samples"]) or not (4 <= data["samples"] <= 120)):
        raise SpecError("samples must be an integer in [4, 120]", path="$.samples")
    if "static_t" in data and (
        not _is_number(data["static_t"]) or not (0.0 <= float(data["static_t"]) <= 1.0)
    ):
        raise SpecError("static_t must be a number in [0, 1]", path="$.static_t")
    if "floor_y" in data and data["floor_y"] is not None and not _is_number(data["floor_y"]):
        raise SpecError("floor_y must be a finite number or null", path="$.floor_y")
    if "floor_x" in data:
        fx = data["floor_x"]
        if not isinstance(fx, list) or len(fx) != 2 or not all(_is_number(v) for v in fx):
            raise SpecError("floor_x must be [x1, x2]", path="$.floor_x")

    if "shadow" in data and data["shadow"] is not None:
        sh = data["shadow"]
        if not isinstance(sh, dict):
            raise SpecError("shadow must be an object or null", path="$.shadow", code="BAD_TYPE")
        _check_keys(sh, _SHADOW_KEYS, "$.shadow")
        for k in ("cx", "y"):
            if k in sh and not _is_number(sh[k]):
                raise SpecError(f"{k} must be a finite number", path=f"$.shadow.{k}")
        for k in ("rx", "ry"):
            if k in sh and (not _is_number(sh[k]) or float(sh[k]) <= 0):
                raise SpecError(f"{k} must be > 0", path=f"$.shadow.{k}")
        if "opacity" in sh and (
            not _is_number(sh["opacity"]) or not (0.0 <= float(sh["opacity"]) <= 1.0)
        ):
            raise SpecError("opacity must be in [0, 1]", path="$.shadow.opacity")

    if "style" in data:
        style = data["style"]
        if not isinstance(style, dict):
            raise SpecError("style must be an object", path="$.style")
        _check_keys(style, STYLE_ROLES, "$.style")
        for k, v in style.items():
            if not isinstance(v, str) or not _HEX_COLOR_RE.match(v):
                raise SpecError(f"Invalid hex color '{v}'", path=f"$.style.{k}")

    bones = data.get("bones")
    if not isinstance(bones, list) or len(bones) < 1:
        raise SpecError("bones must be a non-empty array", path="$.bones")

    # Resolve optional `mirror_of` shorthand before strict validation.
    raw_by_id: dict[str, dict[str, Any]] = {
        str(b["id"]): b for b in bones if isinstance(b, dict) and isinstance(b.get("id"), str)
    }
    resolved_bones: list[Any] = []
    for idx, b in enumerate(bones):
        if isinstance(b, dict) and "mirror_of" in b:
            src_id = b["mirror_of"]
            if not isinstance(src_id, str) or src_id not in raw_by_id:
                raise SpecError(
                    f"mirror_of references unknown bone '{src_id}'",
                    path=f"$.bones[{idx}].mirror_of",
                    code="MISSING_BONE",
                )
            merged = dict(raw_by_id[src_id])
            merged.update({k: v for k, v in b.items() if k != "mirror_of"})
            if "flip_y" not in b:
                merged["flip_y"] = not bool(raw_by_id[src_id].get("flip_y", False))
            resolved_bones.append(merged)
        else:
            resolved_bones.append(b)
    bones = resolved_bones

    bone_ids: set[str] = set()
    parent_map: dict[str, str | None] = {}
    for idx, b in enumerate(bones):
        bp = f"$.bones[{idx}]"
        if not isinstance(b, dict):
            raise SpecError("Bone must be an object", path=bp, code="BAD_TYPE")
        _check_keys(b, _BONE_KEYS, bp)
        bid = b.get("id")
        if not isinstance(bid, str) or not bid.strip():
            raise SpecError("Bone id must be a non-empty string", path=f"{bp}.id")
        if bid in bone_ids:
            raise SpecError(f"Duplicate bone id '{bid}'", path=f"{bp}.id", code="DUPLICATE_ID")
        bone_ids.add(bid)

        length = b.get("length")
        if not _is_number(length) or float(length) < 0:
            raise SpecError("Bone length must be a number >= 0", path=f"{bp}.length")

        parent = b.get("parent")
        if parent is not None and (not isinstance(parent, str) or not parent.strip()):
            raise SpecError("parent must be a non-empty string or null", path=f"{bp}.parent")
        parent_map[bid] = parent

        if "parent_attach" in b and b["parent_attach"] not in ("tip", "origin"):
            raise SpecError("parent_attach must be 'tip' or 'origin'", path=f"{bp}.parent_attach")
        if "origin" in b:
            _check_vec2(b["origin"], f"{bp}.origin")
        if "angle" in b and not _is_number(b["angle"]):
            raise SpecError("angle must be a finite number", path=f"{bp}.angle")
        if "angle_space" in b and b["angle_space"] not in ("world", "local"):
            raise SpecError("angle_space must be 'world' or 'local'", path=f"{bp}.angle_space")
        if "angle_limits" in b and b["angle_limits"] is not None:
            lim = b["angle_limits"]
            if (
                not isinstance(lim, list)
                or len(lim) != 2
                or not _is_number(lim[0])
                or not _is_number(lim[1])
                or float(lim[0]) > float(lim[1])
            ):
                raise SpecError(
                    "angle_limits must be [min_deg, max_deg] with min_deg <= max_deg",
                    path=f"{bp}.angle_limits",
                )
        if "layer" in b and not _is_int(b["layer"]):
            raise SpecError("layer must be an integer", path=f"{bp}.layer")
        if "flip_y" in b and not isinstance(b["flip_y"], bool):
            raise SpecError("flip_y must be a boolean", path=f"{bp}.flip_y")
        if "clip_floor" in b and not isinstance(b["clip_floor"], bool):
            raise SpecError("clip_floor must be a boolean", path=f"{bp}.clip_floor")
        if "halo" in b and (not _is_number(b["halo"]) or float(b["halo"]) < 0):
            raise SpecError("halo must be a number >= 0", path=f"{bp}.halo")
        if "shape" in b:
            _validate_shape(b["shape"], f"{bp}.shape")
        if "end_effector" in b:
            _validate_effector(b["end_effector"], f"{bp}.end_effector")

    # Verify parent references exist and contain no cycles.
    for bid, pid in parent_map.items():
        if pid is not None and pid not in bone_ids:
            raise SpecError(
                f"Bone '{bid}' references missing parent bone '{pid}'",
                path="$.bones",
                code="MISSING_PARENT",
            )
    visited: set[str] = set()
    visiting: set[str] = set()

    def _visit(bid: str) -> None:
        if bid in visited:
            return
        if bid in visiting:
            raise SpecError(
                f"Cycle detected in bone hierarchy involving '{bid}'",
                path="$.bones",
                code="BONE_CYCLE",
            )
        visiting.add(bid)
        p = parent_map[bid]
        if p is not None:
            _visit(p)
        visiting.remove(bid)
        visited.add(bid)

    for bid in bone_ids:
        _visit(bid)

    prop_ids: set[str] = set()
    if "props" in data:
        props = data["props"]
        if not isinstance(props, list):
            raise SpecError("props must be an array", path="$.props")
        for idx, p in enumerate(props):
            pp = f"$.props[{idx}]"
            if not isinstance(p, dict):
                raise SpecError("Prop must be an object", path=pp)
            _check_keys(p, _PROP_KEYS, pp)
            pid = p.get("id")
            if not isinstance(pid, str) or not pid.strip():
                raise SpecError("Prop id must be a non-empty string", path=f"{pp}.id")
            if pid in prop_ids:
                raise SpecError(f"Duplicate prop id '{pid}'", path=f"{pp}.id", code="DUPLICATE_ID")
            prop_ids.add(pid)
            if "shape" not in p:
                raise SpecError("Prop requires 'shape'", path=f"{pp}.shape")
            _validate_shape(p["shape"], f"{pp}.shape")
            if "pos" in p:
                _check_vec2(p["pos"], f"{pp}.pos")
            if "angle" in p and not _is_number(p["angle"]):
                raise SpecError("angle must be a finite number", path=f"{pp}.angle")
            if "layer" in p and not _is_int(p["layer"]):
                raise SpecError("layer must be an integer", path=f"{pp}.layer")
            if "length" in p and (not _is_number(p["length"]) or float(p["length"]) < 0):
                raise SpecError("length must be >= 0", path=f"{pp}.length")

    if "tracks" in data:
        tracks = data["tracks"]
        if not isinstance(tracks, list):
            raise SpecError("tracks must be an array", path="$.tracks")
        for idx, tr in enumerate(tracks):
            from .spec_tracks import validate_track

            validate_track(tr, f"$.tracks[{idx}]", bone_ids, prop_ids)

    return data


def load_spec(path: str | Path) -> dict[str, Any]:
    """Read and strictly validate a kinestick JSON spec file."""
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SpecError(f"Invalid JSON: {exc}", path="$", code="JSON_SYNTAX") from exc
    return validate_spec(raw)


def spec_to_rig(data: dict[str, Any]) -> Rig:
    """Convert a validated spec dict into a Rig object."""
    validated = validate_spec(data)
    vb = validated.get("viewbox", [0.0, 0.0, 240.0, 160.0])
    fx = validated.get("floor_x", [16.0, 224.0])
    style = {**DEFAULT_STYLE, **validated.get("style", {})}

    raw_by_id = {str(b["id"]): b for b in validated["bones"]}
    resolved_bones: list[dict[str, Any]] = []
    for b in validated["bones"]:
        if "mirror_of" in b:
            merged = dict(raw_by_id[b["mirror_of"]])
            merged.update({k: v for k, v in b.items() if k != "mirror_of"})
            if "flip_y" not in b:
                merged["flip_y"] = not bool(raw_by_id[b["mirror_of"]].get("flip_y", False))
            resolved_bones.append(merged)
        else:
            resolved_bones.append(b)

    bones = tuple(
        Bone(
            id=str(b["id"]),
            parent=b.get("parent"),
            parent_attach=str(b.get("parent_attach", "tip")),
            length=float(b["length"]),
            origin=(float(b["origin"][0]), float(b["origin"][1])) if "origin" in b else (0.0, 0.0),
            angle=float(b.get("angle", 0.0)),
            angle_space=str(b.get("angle_space", "world")),
            angle_limits=(
                (float(b["angle_limits"][0]), float(b["angle_limits"][1]))
                if b.get("angle_limits") is not None
                else None
            ),
            layer=int(b.get("layer", 0)),
            flip_y=bool(b.get("flip_y", False)),
            clip_floor=bool(b.get("clip_floor", False)),
            halo=float(b.get("halo", 0.0)),
            shape=b.get("shape"),
            end_effector=b.get("end_effector"),
        )
        for b in resolved_bones
    )
    props = tuple(
        Prop(
            id=str(pr["id"]),
            shape=pr["shape"],
            pos=(float(pr["pos"][0]), float(pr["pos"][1])) if "pos" in pr else (0.0, 0.0),
            angle=float(pr.get("angle", 0.0)),
            layer=int(pr.get("layer", 5)),
            length=float(pr.get("length", 0.0)),
        )
        for pr in validated.get("props", [])
    )
    tracks = tuple(
        Track(
            type=str(tr["type"]),
            keyframes=tuple(dict(kf) for kf in tr.get("keyframes", ())),
            bone=tr.get("bone"),
            bones=tuple(tr.get("bones", ())),
            prop=tr.get("prop"),
            target=tr.get("target"),
            angle_space=tr.get("angle_space"),
            bend_sign=int(tr.get("bend_sign", 1)),
            soft_limit=float(tr.get("soft_limit", 0.985)),
            anchor_root=bool(tr.get("anchor_root", True)),
            tol=float(tr.get("tol", 0.05)),
            max_iter=int(tr.get("max_iter", 12)),
            respect_limits=bool(tr.get("respect_limits", False)),
            contact_bones=tuple(tr.get("contact_bones", ())),
            clearance=float(tr.get("clearance", 0.5)),
        )
        for tr in validated.get("tracks", [])
    )
    return Rig(
        name=str(validated["name"]),
        description=str(validated.get("description", "")),
        viewbox=(float(vb[0]), float(vb[1]), float(vb[2]), float(vb[3])),
        dur=float(validated.get("dur", 2.4)),
        samples=int(validated.get("samples", 24)),
        static_t=float(validated.get("static_t", 0.5)),
        floor_y=None
        if validated.get("floor_y", 136.0) is None
        else float(validated.get("floor_y", 136.0)),
        floor_x=(float(fx[0]), float(fx[1])),
        shadow=dict(validated["shadow"]) if validated.get("shadow") is not None else None,
        style=style,
        bones=bones,
        props=props,
        tracks=tracks,
    )


def rig_to_spec(rig: Rig) -> dict[str, Any]:
    """Serialize a Rig back to a JSON-Schema-compliant spec dict."""
    out: dict[str, Any] = {
        "name": rig.name,
        "viewbox": list(rig.viewbox),
        "dur": rig.dur,
        "samples": rig.samples,
        "static_t": rig.static_t,
        "floor_y": rig.floor_y,
        "floor_x": list(rig.floor_x),
        "style": dict(rig.style),
        "bones": [],
    }
    if rig.shadow is not None:
        out["shadow"] = dict(rig.shadow)
    if rig.description:
        out["description"] = rig.description
    for b in rig.bones:
        bd: dict[str, Any] = {"id": b.id, "length": b.length}
        if b.parent is not None:
            bd["parent"] = b.parent
        if b.parent_attach != "tip":
            bd["parent_attach"] = b.parent_attach
        if b.origin != (0.0, 0.0):
            bd["origin"] = [b.origin[0], b.origin[1]]
        if b.angle != 0.0:
            bd["angle"] = b.angle
        if b.angle_space != "world":
            bd["angle_space"] = b.angle_space
        if b.angle_limits is not None:
            bd["angle_limits"] = [b.angle_limits[0], b.angle_limits[1]]
        if b.layer != 0:
            bd["layer"] = b.layer
        if b.flip_y:
            bd["flip_y"] = True
        if b.clip_floor:
            bd["clip_floor"] = True
        if b.halo > 0:
            bd["halo"] = b.halo
        if b.shape is not None:
            bd["shape"] = b.shape
        if b.end_effector is not None:
            bd["end_effector"] = b.end_effector
        out["bones"].append(bd)
    if rig.props:
        out["props"] = [
            {
                "id": p.id,
                "shape": p.shape,
                "pos": [p.pos[0], p.pos[1]],
                "angle": p.angle,
                "layer": p.layer,
                "length": p.length,
            }
            for p in rig.props
        ]
    if rig.tracks:
        tracks_out: list[dict[str, Any]] = []
        for tr in rig.tracks:
            td: dict[str, Any] = {"type": tr.type, "keyframes": [dict(k) for k in tr.keyframes]}
            if tr.type == "fk":
                td["bone"] = tr.bone
                if tr.target is not None:
                    td["target"] = tr.target
                if tr.angle_space is not None:
                    td["angle_space"] = tr.angle_space
            elif tr.type == "ik_2bone":
                td["bones"] = list(tr.bones)
                td["bend_sign"] = tr.bend_sign
                td["soft_limit"] = tr.soft_limit
            elif tr.type == "fabrik":
                td["bones"] = list(tr.bones)
                td["anchor_root"] = tr.anchor_root
                td["tol"] = tr.tol
                td["max_iter"] = tr.max_iter
                if tr.respect_limits:
                    td["respect_limits"] = True
            elif tr.type == "floor_pin":
                td = {
                    "type": "floor_pin",
                    "bone": tr.bone,
                    "contact_bones": list(tr.contact_bones),
                    "clearance": tr.clearance,
                }
            elif tr.type == "effector_state":
                td["bone"] = tr.bone
            elif tr.type == "prop_attach":
                td["prop"] = tr.prop
            tracks_out.append(td)
        out["tracks"] = tracks_out
    return out
