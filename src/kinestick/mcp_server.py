"""Minimal zero-dependency stdio MCP server exposing kinestick tools.

Implements Model Context Protocol JSON-RPC 2.0 over stdin/stdout without any
third-party packages. Tools: kinestick_schema, kinestick_compile,
kinestick_validate, kinestick_inspect, kinestick_init.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .emit_smil import emit_svg
from .presets import TEMPLATE_NAMES, get_template_rig
from .rig import evaluate_rig
from .spec import SpecError, rig_to_spec, spec_to_rig
from .validator import DEFAULT_MAX_BYTES, validate_rig, validate_svg

TOOLS: list[dict[str, Any]] = [
    {
        "name": "kinestick_schema",
        "description": "Return the authoritative Draft 2020-12 JSON Schema for kinestick rig specs.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "kinestick_compile",
        "description": "Compile a declarative JSON rig spec into a deterministic SMIL SVG with validation diagnostics.",
        "inputSchema": {
            "type": "object",
            "required": ["spec"],
            "properties": {
                "spec": {"type": "object"},
                "max_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "kinestick_validate",
        "description": "Validate an SVG string against XML, SMIL, static-fallback, and byte-budget invariants.",
        "inputSchema": {
            "type": "object",
            "required": ["svg"],
            "properties": {
                "svg": {"type": "string"},
                "max_bytes": {"type": "integer", "default": DEFAULT_MAX_BYTES},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "kinestick_inspect",
        "description": "Query exact world-space bone joints, effector tips, and prop positions at normalized time t.",
        "inputSchema": {
            "type": "object",
            "required": ["spec", "t"],
            "properties": {
                "spec": {"type": "object"},
                "t": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "kinestick_init",
        "description": "Generate a starter declarative JSON rig spec from a built-in template.",
        "inputSchema": {
            "type": "object",
            "required": ["template"],
            "properties": {
                "template": {
                    "type": "string",
                    "enum": list(TEMPLATE_NAMES),
                }
            },
            "additionalProperties": False,
        },
    },
]


def _load_template(name: str) -> dict[str, Any]:
    return rig_to_spec(get_template_rig(name))


def handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a single MCP tool call and return its JSON-serializable payload."""
    if name == "kinestick_schema":
        schema_path = Path(__file__).resolve().parents[2] / "schemas" / "kinestick.schema.json"
        return json.loads(schema_path.read_text(encoding="utf-8"))

    if name == "kinestick_compile":
        try:
            rig = spec_to_rig(arguments["spec"])
        except SpecError as exc:
            return {"ok": False, "diagnostics": [exc.to_diagnostic()]}
        svg = emit_svg(rig)
        max_b = int(arguments.get("max_bytes", DEFAULT_MAX_BYTES))
        diags = [d.to_dict() for d in validate_rig(rig) + validate_svg(svg, max_bytes=max_b)]
        ok = not any(d["severity"] == "error" for d in diags)
        return {"ok": ok, "bytes": len(svg.encode("utf-8")), "svg": svg, "diagnostics": diags}

    if name == "kinestick_validate":
        max_b = int(arguments.get("max_bytes", DEFAULT_MAX_BYTES))
        diags = [d.to_dict() for d in validate_svg(str(arguments["svg"]), max_bytes=max_b)]
        ok = not any(d["severity"] == "error" for d in diags)
        return {"ok": ok, "diagnostics": diags}

    if name == "kinestick_inspect":
        try:
            rig = spec_to_rig(arguments["spec"])
        except SpecError as exc:
            return {"ok": False, "diagnostics": [exc.to_diagnostic()]}
        t = float(arguments["t"])
        fr = evaluate_rig(rig, t)
        return {
            "ok": True,
            "t": t,
            "bones": {
                b.id: {
                    "pos": [round(fr.bone_pos[b.id][0], 2), round(fr.bone_pos[b.id][1], 2)],
                    "end": [round(fr.bone_end[b.id][0], 2), round(fr.bone_end[b.id][1], 2)],
                    "angle": round(fr.bone_angle[b.id], 2),
                }
                for b in rig.bones
            },
            "props": {
                p.id: {
                    "pos": [round(fr.prop_pos[p.id][0], 2), round(fr.prop_pos[p.id][1], 2)],
                    "angle": round(fr.prop_angle[p.id], 2),
                }
                for p in rig.props
            },
        }

    if name == "kinestick_init":
        return {"ok": True, "spec": _load_template(str(arguments["template"]))}

    raise ValueError(f"Unknown MCP tool '{name}'")


def serve_stdio() -> int:
    """Run the JSON-RPC 2.0 MCP server loop over stdin/stdout."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        if method == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "kinestick", "version": "0.1.0"},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            try:
                payload = handle_tool_call(str(params["name"]), dict(params.get("arguments") or {}))
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload)}],
                    "isError": payload.get("ok") is False,
                }
            except Exception as exc:
                result = {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                }
        else:
            if req_id is None:
                continue
            sys.stdout.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )
                + "\n"
            )
            sys.stdout.flush()
            continue

        if req_id is not None:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}) + "\n")
            sys.stdout.flush()
    return 0
