# kinestick

Zero-dependency Python 2D FK/IK/FABRIK compiler that turns declarative JSON rigs (or Python) into tiny, deterministic, Safari-safe SMIL SVGs—built for robotics, diagrams, UI motion, and AI agents.

## Gallery

| ![Planar Robot Arm](examples/out/robot_arm.svg) | ![Articulating Desk Lamp](examples/out/desk_lamp.svg) | ![Humanoid Walk Cycle](examples/out/walk_cycle.svg) |
| :---: | :---: | :---: |
| **`robot_arm.svg`** — 3-link truss arm, FABRIK & claw gripper | **`desk_lamp.svg`** — 2-link lamp & wedge light cone | **`walk_cycle.svg`** — 2.5D gait with near/far depth |
| ![Ergonomic Box Lift](examples/out/box_lift.svg) | ![Greeting Wave](examples/out/wave_greeting.svg) | ![Bodyweight Squat](examples/out/squat.svg) |
| **`box_lift.svg`** — 2-bone IK, `grip` hand & prop attach | **`wave_greeting.svg`** — Compact UI spot wave (`open`) | **`squat.svg`** — Neutral squat with pinned ankles |

All 6 SVGs above are compiled directly from declarative JSON specs in [`examples/specs/`](examples/specs/) and validated under a **15 KB** byte budget with zero external dependencies.

## Features

- **Zero runtime dependencies** (Python `>= 3.10`, pure stdlib).
- **Agent-friendly first:** Declarative JSON spec + authoritative Draft 2020-12 JSON Schema (`kinestick schema`) + strict shape gate + structured JSON diagnostics.
- **Flexible rigid shapes:** Author links and parts in local `(0, 0) -> (L, 0)` bone space using `stroke`, `capsule`, `tapered`, `rect`, `truss`, `circle`, `wedge`, `polygon`, `path`, and layered `group` compositions.
- **End effectors:** Terminal attachments `open`, `flat`, `grip`, and `claw` (with animated jaw angle).
- **Domain-agnostic core:** Zero hardcoded humanoid assumptions in `kinematics.py`, `shapes.py`, `rig.py`, or `emit_smil.py`. Optional presets live side-by-side in `kinestick.presets.robotics` and `kinestick.presets.humanoid`.
- **Deterministic & Safari-safe SMIL:** Nested `<g>` `translate` + unwrapped `rotate` `<animateTransform>`, constant-track collapsing, CSS pruning with literal hex fallbacks before every `var(--ks-*, ...)`, deduplicated `keyTimes`, and `prefers-reduced-motion: reduce` static fallback.

## Quick Start (JSON + CLI)

```bash
pip install -e .

# Inspect the authoritative Draft 2020-12 JSON Schema
kinestick schema

# Generate a starter spec from a built-in template (robot-arm, walk-cycle, run-cycle, sit-to-stand, quadruped)
kinestick init quadruped -o quad.json

# Compile a declarative rig spec and validate invariants (supports `-` piping and `--theme`)
kinestick compile examples/specs/robot_arm.json -o robot_arm.svg --validate --json --theme blueprint

# Query exact world-space bone joints, effector tips, and props at time t (great for snapping props)
kinestick inspect examples/specs/robot_arm.json --t 0.16 --json

# Generate a zero-dependency 4-frame SVG contact-sheet filmstrip
kinestick sheet examples/specs/walk_cycle.json -o walk_sheet.svg

# Compare two rig specs (bytes, added/removed bones, max pose delta)
kinestick diff examples/specs/walk_cycle.json examples/specs/squat.json --json

# Generate a single-file interactive HTML viewer with live --ks-* theme pickers
kinestick view examples/specs/walk_cycle.json -o walk_viewer.html --theme paper

# Validate any compiled SVG independently
kinestick validate robot_arm.svg --json

# Regenerate and validate all 6 example SVGs
kinestick render-examples --validate

# Run the zero-dependency stdio MCP server
kinestick mcp
```

Minimal JSON spec:

```json
{
  "name": "Two-Link Linkage",
  "viewbox": [0, 0, 240, 160],
  "dur": 2.4,
  "floor_y": 136,
  "bones": [
    {
      "id": "arm_a",
      "length": 44,
      "origin": [90, 120],
      "angle": -60,
      "shape": { "type": "truss", "width": 10, "bays": 3 }
    },
    {
      "id": "arm_b",
      "parent": "arm_a",
      "length": 36,
      "angle": 10,
      "shape": { "type": "capsule", "width": 7 },
      "end_effector": { "type": "claw", "open_angle_deg": 28 }
    }
  ],
  "tracks": [
    {
      "type": "ik_2bone",
      "bones": ["arm_a", "arm_b"],
      "bend_sign": -1,
      "keyframes": [
        { "t": 0.0, "target": [146, 98], "easing": "ease_in_out" },
        { "t": 0.5, "target": [132, 62], "easing": "ease_in_out" },
        { "t": 1.0, "target": [146, 98], "easing": "ease_in_out" }
      ]
    }
  ]
}
```

## Python API

```python
from kinestick import Track, emit_svg, validate_rig, validate_svg
from kinestick.presets.robotics import build_planar_arm_rig

rig = build_planar_arm_rig(
    name="Demo Planar Arm",
    tracks=[
        Track(
            type="fabrik",
            bones=("link_1", "link_2", "link_3"),
            keyframes=(
                {"t": 0.0, "target": [140.0, 118.0], "easing": "ease_in_out"},
                {"t": 0.5, "target": [128.0, 66.0], "easing": "ease_in_out"},
                {"t": 1.0, "target": [140.0, 118.0], "easing": "ease_in_out"},
            ),
        )
    ],
)

svg = emit_svg(rig)
assert not (validate_rig(rig) + validate_svg(svg))
```

## Shapes, End Effectors & Theme Tokens

| Category | Options |
| --- | --- |
| **Primitives** | `stroke`, `capsule`, `tapered`, `rect`, `truss`, `circle`, `wedge`, `polygon`, `path` |
| **Composition** | `group` (layered children with `role`, `fill`/`stroke`, `offset`, `rotate`, `flip_y`, `opacity`) |
| **End effectors** | `open`, `flat`, `grip`, `claw` (`open_angle_deg`) |
| **Themes (`--theme`)** | `dark`, `light`, `blueprint`, `paper` |
| **Theme tokens** | `--ks-bg`, `--ks-fg`, `--ks-dim`, `--ks-accent`, `--ks-muted`, `--ks-floor` |

Every CSS declaration emits a literal hex fallback immediately before `var(--ks-*, ...)` so static SVG rasterizers and live themeable browsers both render accurate colors.

## CLI Exit Codes & Diagnostics

| Exit code | Meaning |
| --- | --- |
| `0` | Success (compiled and/or validated cleanly) |
| `1` | Validation or invariant error (`VIEWBOX_CLIP`, `FLOOR_PENETRATION`, `IK_UNREACHABLE`, `ROM_VIOLATION`, `LOOP_SEAM`, `PROP_TELEPORT`, `SMIL_INVALID`, `FILE_SIZE_BUDGET`) |
| `2` | Spec shape/schema/JSON syntax error or invalid CLI usage |

Example `--json` validation diagnostic:

```json
{
  "ok": false,
  "output": "out.svg",
  "bytes": 12003,
  "diagnostics": [
    {
      "code": "IK_UNREACHABLE",
      "severity": "error",
      "bone": "forearm",
      "t": 0.0,
      "detail": "Target distance 45.3 exceeds chain reach 37.0 (shortfall 8.3).",
      "hint": "Move the IK/FABRIK target closer to the chain root or lengthen the bones."
    }
  ]
}
```

## Development

```bash
pip install -e ".[dev]"
ruff check src tests examples
pytest
kinestick render-examples --validate
```

## Optional Preview Rasterizer

`kinestick preview` uses pure stdlib detection and cleanly degrades with a structured JSON hint if no rasterizer is installed. To enable PNG rendering, install one of `cairosvg` (`pip install cairosvg`), `rsvg-convert`, or `inkscape`.

## License

MIT
