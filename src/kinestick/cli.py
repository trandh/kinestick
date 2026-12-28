"""Agent-friendly CLI for kinestick.

Exit codes:
    0 = success
    1 = validation / invariant error
    2 = spec / schema / usage error
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .emit_smil import emit_svg
from .kinematics import wrap_angle_deg
from .presets import TEMPLATE_NAMES, get_template_rig
from .preview import render_preview
from .rig import THEMES, apply_theme, evaluate_rig
from .shapes import effector_tip_offset
from .sheet import emit_contact_sheet_svg
from .spec import SpecError, load_spec, rig_to_spec, spec_to_rig, validate_spec
from .validator import DEFAULT_MAX_BYTES, validate_rig, validate_svg
from .viewer import build_viewer_html


def _find_schema_path() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "schemas" / "kinestick.schema.json",
        Path.cwd() / "schemas" / "kinestick.schema.json",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def _find_examples_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "examples",
        Path.cwd() / "examples",
    ]
    for cand in candidates:
        if (cand / "specs").is_dir():
            return cand
    return candidates[0]


def _emit_output(payload: dict[str, Any], as_json: bool, text: str) -> None:
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(text)


def _read_spec_arg(spec_arg: str) -> dict[str, Any]:
    if spec_arg == "-":
        try:
            raw = json.loads(sys.stdin.read())
        except json.JSONDecodeError as exc:
            raise SpecError(
                f"Invalid JSON from stdin: {exc}", path="$", code="JSON_SYNTAX"
            ) from exc
        return validate_spec(raw)
    return load_spec(spec_arg)


def _cmd_compile(args: argparse.Namespace) -> int:
    try:
        spec = _read_spec_arg(args.spec)
        rig = spec_to_rig(spec)
        if args.theme:
            rig = apply_theme(rig, args.theme)
    except (SpecError, OSError, ValueError) as exc:
        diag = (
            exc.to_diagnostic()
            if isinstance(exc, SpecError)
            else {
                "code": "IO_ERROR",
                "severity": "error",
                "bone": None,
                "t": None,
                "detail": str(exc),
                "hint": "Check that the spec file path exists and is readable UTF-8 JSON.",
            }
        )
        _emit_output({"ok": False, "diagnostics": [diag]}, args.json, f"ERROR: {diag['detail']}")
        return 2

    svg = emit_svg(rig)
    byte_size = len(svg.encode("utf-8"))
    if args.output == "-":
        if not args.json:
            sys.stdout.write(svg)
            return 0
    else:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8")

    diags: list[dict[str, Any]] = []
    if args.validate:
        rig_diags = validate_rig(rig)
        svg_diags = validate_svg(svg, max_bytes=args.max_bytes)
        diags = [d.to_dict() for d in rig_diags + svg_diags]

    preview_info: dict[str, Any] | None = None
    if args.preview and args.output != "-":
        preview_info = render_preview(Path(args.output), Path(args.preview))

    has_errors = any(d["severity"] == "error" for d in diags)
    payload: dict[str, Any] = {
        "ok": not has_errors,
        "output": args.output,
        "bytes": byte_size,
        "diagnostics": diags,
    }
    if args.output == "-" and args.json:
        payload["svg"] = svg
    if preview_info is not None:
        payload["preview"] = preview_info

    if has_errors:
        msg = f"Compiled {args.output} ({byte_size} bytes) with {len(diags)} validation error(s)."
        _emit_output(payload, args.json, msg)
        return 1

    msg = f"Compiled {args.output} ({byte_size} bytes)."
    if preview_info and not preview_info.get("ok"):
        msg += f" Preview skipped: {preview_info['hint']}"
    _emit_output(payload, args.json, msg)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    svg_path = Path(args.svg)
    try:
        svg_text = svg_path.read_text(encoding="utf-8")
    except OSError as exc:
        diag = {
            "code": "IO_ERROR",
            "severity": "error",
            "bone": None,
            "t": None,
            "detail": str(exc),
            "hint": "Check that the SVG file exists and is readable.",
        }
        _emit_output({"ok": False, "diagnostics": [diag]}, args.json, f"ERROR: {diag['detail']}")
        return 2

    diags = [d.to_dict() for d in validate_svg(svg_text, max_bytes=args.max_bytes)]
    has_errors = any(d["severity"] == "error" for d in diags)
    payload = {
        "ok": not has_errors,
        "file": str(svg_path),
        "bytes": len(svg_text.encode("utf-8")),
        "diagnostics": diags,
    }
    text = (
        f"OK: {svg_path} ({payload['bytes']} bytes)"
        if not has_errors
        else f"FAIL: {svg_path} ({len(diags)} diagnostic(s))"
    )
    _emit_output(payload, args.json, text)
    return 1 if has_errors else 0


def _cmd_schema(_args: argparse.Namespace) -> int:
    schema_path = _find_schema_path()
    if not schema_path.is_file():
        print(f"ERROR: schema not found at {schema_path}", file=sys.stderr)
        return 2
    sys.stdout.write(schema_path.read_text(encoding="utf-8"))
    return 0


def _cmd_render_examples(args: argparse.Namespace) -> int:
    examples_dir = _find_examples_dir()
    specs_dir = examples_dir / "specs"
    out_dir = examples_dir / "out"
    if not specs_dir.is_dir():
        _emit_output(
            {"ok": False, "error": f"Specs directory not found: {specs_dir}"},
            args.json,
            f"ERROR: specs directory not found: {specs_dir}",
        )
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    spec_files = sorted(specs_dir.glob("*.json"))
    results: list[dict[str, Any]] = []
    any_err = False
    any_spec_err = False

    for sp in spec_files:
        out_svg = out_dir / f"{sp.stem}.svg"
        try:
            spec = load_spec(sp)
            rig = spec_to_rig(spec)
        except SpecError as exc:
            any_spec_err = True
            results.append({"spec": sp.name, "ok": False, "diagnostics": [exc.to_diagnostic()]})
            continue
        svg = emit_svg(rig)
        out_svg.write_text(svg, encoding="utf-8")
        diags: list[dict[str, Any]] = []
        if args.validate:
            diags = [
                d.to_dict() for d in validate_rig(rig) + validate_svg(svg, max_bytes=args.max_bytes)
            ]
        ok = not any(d["severity"] == "error" for d in diags)
        if not ok:
            any_err = True
        results.append(
            {
                "spec": sp.name,
                "output": str(out_svg),
                "bytes": len(svg.encode("utf-8")),
                "ok": ok,
                "diagnostics": diags,
            }
        )

    payload = {"ok": not (any_err or any_spec_err), "count": len(results), "examples": results}
    lines = [
        f"  {'OK' if r['ok'] else 'FAIL'} {r['spec']} -> {r.get('bytes', 0)} bytes" for r in results
    ]
    _emit_output(payload, args.json, "Rendered examples:\n" + "\n".join(lines))
    if any_spec_err:
        return 2
    if any_err:
        return 1
    return 0


def _cmd_preview(args: argparse.Namespace) -> int:
    info = render_preview(Path(args.svg), Path(args.output))
    if info["ok"]:
        _emit_output(info, args.json, f"Preview written to {info['output']} via {info['backend']}.")
        return 0
    _emit_output(info, args.json, f"Preview unavailable: {info['hint']}")
    return 1


def _cmd_inspect(args: argparse.Namespace) -> int:
    import math

    try:
        rig = spec_to_rig(_read_spec_arg(args.spec))
    except (SpecError, OSError) as exc:
        diag = (
            exc.to_diagnostic()
            if isinstance(exc, SpecError)
            else {
                "code": "IO_ERROR",
                "severity": "error",
                "bone": None,
                "t": None,
                "detail": str(exc),
                "hint": "Check that the spec file path exists and is readable UTF-8 JSON.",
            }
        )
        _emit_output({"ok": False, "diagnostics": [diag]}, args.json, f"ERROR: {diag['detail']}")
        return 2

    t = max(0.0, min(1.0, float(args.t)))
    fr = evaluate_rig(rig, t)
    bones_out: dict[str, Any] = {}
    for b in rig.bones:
        entry: dict[str, Any] = {
            "pos": [round(fr.bone_pos[b.id][0], 2), round(fr.bone_pos[b.id][1], 2)],
            "end": [round(fr.bone_end[b.id][0], 2), round(fr.bone_end[b.id][1], 2)],
            "angle": round(fr.bone_angle[b.id], 2),
        }
        if b.end_effector is not None:
            st = fr.effector_states.get(b.id)
            eff_off = effector_tip_offset(b.end_effector, st.state if st else None)
            rad = math.radians(fr.bone_angle[b.id])
            entry["effector_tip"] = [
                round(fr.bone_end[b.id][0] + eff_off * math.cos(rad), 2),
                round(fr.bone_end[b.id][1] + eff_off * math.sin(rad), 2),
            ]
        bones_out[b.id] = entry

    props_out = {
        p.id: {
            "pos": [round(fr.prop_pos[p.id][0], 2), round(fr.prop_pos[p.id][1], 2)],
            "angle": round(fr.prop_angle[p.id], 2),
        }
        for p in rig.props
    }
    payload = {"ok": True, "t": t, "bones": bones_out, "props": props_out}
    lines = [f"Pose at t={t:.3f}:"] + [
        f"  bone {bid}: pos={v['pos']} end={v['end']} angle={v['angle']}"
        for bid, v in bones_out.items()
    ]
    _emit_output(payload, args.json, "\n".join(lines))
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    spec = rig_to_spec(get_template_rig(args.template))
    rendered = json.dumps(spec, indent=2) + "\n"
    if args.output == "-":
        sys.stdout.write(rendered)
    else:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Wrote template '{args.template}' to {out_path}")
    return 0


def _cmd_view(args: argparse.Namespace) -> int:
    try:
        rig = spec_to_rig(_read_spec_arg(args.spec))
        if args.theme:
            rig = apply_theme(rig, args.theme)
    except (SpecError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    svg = emit_svg(rig)
    diags = [d.to_dict() for d in validate_rig(rig) + validate_svg(svg)]
    doc = build_viewer_html(rig, svg, diags)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    print(f"Wrote interactive HTML viewer to {out_path}")
    return 0


def _cmd_sheet(args: argparse.Namespace) -> int:
    try:
        rig = spec_to_rig(_read_spec_arg(args.spec))
        if args.theme:
            rig = apply_theme(rig, args.theme)
    except (SpecError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    times = [float(tok.strip()) for tok in args.times.split(",") if tok.strip()]
    svg = emit_contact_sheet_svg(rig, times=times)
    if args.output == "-":
        sys.stdout.write(svg)
        return 0
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    print(f"Wrote contact sheet ({len(times)} frames) to {out_path}")
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    import math

    try:
        rig_a = spec_to_rig(load_spec(args.spec_a))
        rig_b = spec_to_rig(load_spec(args.spec_b))
    except (SpecError, OSError) as exc:
        _emit_output({"ok": False, "error": str(exc)}, args.json, f"ERROR: {exc}")
        return 2

    ids_a = {b.id for b in rig_a.bones}
    ids_b = {b.id for b in rig_b.bones}
    common = sorted(ids_a & ids_b)
    bytes_a = len(emit_svg(rig_a).encode("utf-8"))
    bytes_b = len(emit_svg(rig_b).encode("utf-8"))
    max_pos_delta = 0.0
    max_ang_delta = 0.0
    max_bone: str | None = None
    for i in range(9):
        t = i / 8.0
        fa = evaluate_rig(rig_a, t)
        fb = evaluate_rig(rig_b, t)
        for bid in common:
            dp = math.hypot(
                fb.bone_end[bid][0] - fa.bone_end[bid][0],
                fb.bone_end[bid][1] - fa.bone_end[bid][1],
            )
            da = abs(wrap_angle_deg(fb.bone_angle[bid] - fa.bone_angle[bid]))
            if dp > max_pos_delta:
                max_pos_delta = dp
                max_bone = bid
            if da > max_ang_delta:
                max_ang_delta = da
    payload = {
        "ok": True,
        "added_bones": sorted(ids_b - ids_a),
        "removed_bones": sorted(ids_a - ids_b),
        "bytes_a": bytes_a,
        "bytes_b": bytes_b,
        "bytes_delta": bytes_b - bytes_a,
        "max_pos_delta_px": round(max_pos_delta, 2),
        "max_angle_delta_deg": round(max_ang_delta, 2),
        "max_delta_bone": max_bone,
    }
    msg = (
        f"Diff: bytes {bytes_a} -> {bytes_b} ({bytes_b - bytes_a:+d}), "
        f"max_pos_delta={max_pos_delta:.2f}px ({max_bone}), "
        f"max_angle_delta={max_ang_delta:.2f}deg"
    )
    _emit_output(payload, args.json, msg)
    return 0


def _cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import serve_stdio

    return serve_stdio()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kinestick",
        description="Deterministic 2D FK/IK/FABRIK to SMIL SVG compiler.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_compile = sub.add_parser("compile", help="Compile a JSON spec to an animated SMIL SVG.")
    p_compile.add_argument("spec", help="Path to input JSON rig specification.")
    p_compile.add_argument("-o", "--output", required=True, help="Output SVG path.")
    p_compile.add_argument(
        "--validate", action="store_true", help="Run semantic and SVG invariant checks."
    )
    p_compile.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    p_compile.add_argument("--preview", help="Optional PNG preview output path.")
    p_compile.add_argument(
        "--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="Max SVG byte budget."
    )
    p_compile.add_argument(
        "--theme", choices=sorted(THEMES), default=None, help="Override style palette preset."
    )
    p_compile.set_defaults(func=_cmd_compile)

    p_validate = sub.add_parser(
        "validate", help="Validate an SVG file against SMIL and budget invariants."
    )
    p_validate.add_argument("svg", help="Path to SVG file.")
    p_validate.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output."
    )
    p_validate.add_argument(
        "--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="Max SVG byte budget."
    )
    p_validate.set_defaults(func=_cmd_validate)

    p_schema = sub.add_parser("schema", help="Print the authoritative Draft 2020-12 JSON Schema.")
    p_schema.set_defaults(func=_cmd_schema)

    p_examples = sub.add_parser(
        "render-examples", help="Regenerate all example SVGs in examples/out/."
    )
    p_examples.add_argument(
        "--validate", action="store_true", help="Validate each generated example."
    )
    p_examples.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output."
    )
    p_examples.add_argument(
        "--max-bytes", type=int, default=DEFAULT_MAX_BYTES, help="Max SVG byte budget."
    )
    p_examples.set_defaults(func=_cmd_render_examples)

    p_preview = sub.add_parser(
        "preview", help="Render an SVG preview PNG via an optional rasterizer."
    )
    p_preview.add_argument("svg", help="Path to input SVG file.")
    p_preview.add_argument("-o", "--output", required=True, help="Output PNG path.")
    p_preview.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    p_preview.set_defaults(func=_cmd_preview)

    p_inspect = sub.add_parser(
        "inspect", help="Query exact world-space bone joints, effector tips, and props at time t."
    )
    p_inspect.add_argument("spec", help="Path to JSON rig spec (or '-' for stdin).")
    p_inspect.add_argument("--t", type=float, default=0.0, help="Normalized time in [0, 1].")
    p_inspect.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    p_inspect.set_defaults(func=_cmd_inspect)

    p_init = sub.add_parser("init", help="Generate a starter JSON spec from a built-in template.")
    p_init.add_argument(
        "template",
        choices=TEMPLATE_NAMES,
        help="Preset template name.",
    )
    p_init.add_argument("-o", "--output", default="-", help="Output JSON path (default: stdout).")
    p_init.set_defaults(func=_cmd_init)

    p_view = sub.add_parser("view", help="Write a self-contained HTML live viewer for a rig spec.")
    p_view.add_argument("spec", help="Path to JSON rig spec (or '-' for stdin).")
    p_view.add_argument("-o", "--output", required=True, help="Output HTML path.")
    p_view.add_argument(
        "--theme", choices=sorted(THEMES), default=None, help="Override style palette preset."
    )
    p_view.set_defaults(func=_cmd_view)

    p_sheet = sub.add_parser(
        "sheet", help="Emit a zero-dependency multi-frame SVG contact-sheet filmstrip."
    )
    p_sheet.add_argument("spec", help="Path to JSON rig spec (or '-' for stdin).")
    p_sheet.add_argument("-o", "--output", default="-", help="Output SVG path (default: stdout).")
    p_sheet.add_argument(
        "--times",
        default="0.0,0.25,0.5,0.75",
        help="Comma-separated normalized sample times in [0, 1].",
    )
    p_sheet.add_argument(
        "--theme", choices=sorted(THEMES), default=None, help="Override style palette preset."
    )
    p_sheet.set_defaults(func=_cmd_sheet)

    p_diff = sub.add_parser(
        "diff", help="Compare two rig specs (bytes, added/removed bones, max pose delta)."
    )
    p_diff.add_argument("spec_a", help="Baseline JSON rig spec.")
    p_diff.add_argument("spec_b", help="Updated JSON rig spec.")
    p_diff.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    p_diff.set_defaults(func=_cmd_diff)

    p_mcp = sub.add_parser("mcp", help="Run the zero-dependency stdio MCP server.")
    p_mcp.set_defaults(func=_cmd_mcp)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code == 0:
            return 0
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
