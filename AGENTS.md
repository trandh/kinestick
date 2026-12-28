# AGENTS.md — kinestick Contributor Guide

Instructions for AI agents and contributors modifying the `kinestick` repository.

## Stack & Design Constraints
- **Python:** `>= 3.10`, `src/` layout (`src/kinestick/`).
- **Zero runtime dependencies:** `pyproject.toml` `dependencies = []` must remain empty.
- **Optional dev extras:** `pytest`, `ruff`, `jsonschema`.
- **Optional previewer:** Detects `cairosvg`, `rsvg-convert`, or `inkscape` at runtime without importing them unconditionally.

## Repository Map
- `src/kinestick/kinematics.py` — Pure-stdlib 2D FK, analytical 2-bone IK, FABRIK, pinned chains, floor clamping, angle wrapping/unwrapping, and easing functions.
- `src/kinestick/shapes.py` — Composable local-space `(0, 0) -> (L, 0)` rigid shape descriptors, `shape_bottom_offset()`, and end effectors (`open`, `flat`, `grip`, `claw`).
- `src/kinestick/rig.py` — Bone tree/DAG, props, `THEMES` / `apply_theme()`, tracks (`fk`, `ik_2bone`, `fabrik`, `floor_pin`, `effector_state`, `prop_attach`), and deterministic `evaluate_rig()`.
- `src/kinestick/emit_smil.py` — Deterministic Safari-safe SMIL SVG emitter with `--ks-*` CSS tokens, literal hex fallbacks, and opt-in `clip_floor` world-space clipping.
- `src/kinestick/spec.py` — Strict zero-dependency shape-gate validator (with `mirror_of`), `spec_to_rig`, and `rig_to_spec`.
- `src/kinestick/spec_tracks.py` — Cohesive keyframe track validators extracted from `spec.py`.
- `src/kinestick/validator.py` — Semantic & SVG invariant checks emitting structured diagnostics (`VIEWBOX_CLIP`, `FLOOR_PENETRATION`, `IK_UNREACHABLE`, `ROM_VIOLATION`, `LOOP_SEAM`, `PROP_TELEPORT`, `SMIL_INVALID`, `FILE_SIZE_BUDGET`).
- `src/kinestick/cli.py` — Subcommands (`compile`, `validate`, `schema`, `render-examples`, `preview`, `inspect`, `init`, `view`, `sheet`, `diff`, `mcp`) with `--json`, `--theme`, `-` stdin/stdout piping, and exit codes `0`/`1`/`2`.
- `src/kinestick/preview.py` — Optional PNG preview wrapper with clean degradation.
- `src/kinestick/sheet.py` — Zero-dependency multi-frame SVG contact-sheet filmstrip generator.
- `src/kinestick/viewer.py` — Single-file HTML live viewer generator with `--ks-*` theme controls.
- `src/kinestick/mcp_server.py` — Pure-stdlib JSON-RPC stdio MCP server exposing kinestick tools.
- `src/kinestick/presets/__init__.py` — Single authoritative `TEMPLATE_NAMES` / `get_template_rig()` registry shared by `cli.py` and `mcp_server.py`.
- `src/kinestick/presets/humanoid.py` — Neutral side-view humanoid skeleton, 7.5-head proportions, foot+toe hinge, and overridable ROM defaults.
- `src/kinestick/presets/humanoid_gaits.py` — Winter walk cycle, run cycle, and sit-to-stand builders.
- `src/kinestick/presets/quadruped.py` — Planar 4-legged quadruped preset driven by Hildebrand walk/trot gait diagrams.
- `src/kinestick/presets/robotics.py` — Optional planar N-link truss arm + claw gripper builder.
- `schemas/kinestick.schema.json` — Authoritative Draft 2020-12 JSON Schema.
- `examples/specs/` & `examples/out/` — 6 declarative JSON specs and deterministic compiled SVGs.
- `tests/` — Unit, schema parity, determinism, diagnostic, and CLI tests.

## Commands
```bash
pip install -e ".[dev]"
ruff check src tests examples
pytest
kinestick render-examples --validate
```

## Negative Rules
1. **Do NOT add runtime dependencies** to `[project.dependencies]`.
2. **Do NOT put humanoid/domain assumptions** into `kinematics.py`, `shapes.py`, `rig.py`, `emit_smil.py`, `spec.py`, or `validator.py`. Keep domain helpers inside `src/kinestick/presets/`.
3. **Do NOT emit `var(--ks-*, ...)` without an immediate literal hex fallback** on the preceding declaration.
4. **Do NOT introduce non-determinism** (timestamps, random IDs, unsorted set iteration) in `emit_smil.py`.
5. **Do NOT silently coerce spec values** in `spec.py`. Keep `spec.py` and `schemas/kinestick.schema.json` strictly synchronized.
6. **Do NOT commit personal paths, emails, or external product names** into code, docs, or examples.

## Definition of Done
- `ruff check src tests examples` passes with zero errors.
- `pytest` passes (including `jsonschema` Draft 2020-12 parity and byte-for-byte determinism).
- `kinestick render-examples --validate` exits `0` and leaves all examples under 15 KB.
- Any schema change updates both `schemas/kinestick.schema.json` and `src/kinestick/spec.py` with tests.
