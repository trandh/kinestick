---
name: kinestick
description: Compile declarative 2D articulated rig JSON specs into tiny, deterministic, Safari-safe SMIL SVGs using the zero-dependency kinestick CLI and validate them with machine-readable JSON diagnostics.
---

# kinestick Agent Skill

Use `kinestick` whenever you need to generate a crisp, lightweight, looping 2D vector animation (robotics arms, mechanical linkages, lamps, diagrams, UI spot illustrations, or neutral side-view humanoids) as a self-contained SMIL SVG.

## Coordinate System

- SVG user space: `+x` is **right**, `+y` is **down**.
- Default `viewbox`: `[0, 0, 240, 160]`. Default `floor_y`: `136`.
- Angles in degrees: `0` = right (`+x`), `90` = down (`+y`), `-90` = up (`-y`), `180` = left (`-x`).
- Every bone shape is authored in **local bone space `(0, 0) -> (length, 0)`**.
  - `(0, 0)` is the proximal joint (where the bone attaches to its parent).
  - `(length, 0)` is the distal joint (where child bones or `end_effector` attach).
- Child bones default to `parent_attach: "tip"` (attached to parent `(length, 0)`). Use `parent_attach: "origin"` to branch multiple limbs from the same joint (e.g., hip or chassis hub).

## Minimal Valid JSON Spec

```json
{
  "name": "Simple Arm",
  "viewbox": [0, 0, 240, 160],
  "dur": 2.4,
  "samples": 24,
  "floor_y": 136,
  "bones": [
    {
      "id": "link_1",
      "length": 44,
      "origin": [90, 120],
      "angle": -60,
      "shape": { "type": "truss", "width": 10, "bays": 3, "role": "fg", "bolt_role": "accent" }
    },
    {
      "id": "link_2",
      "parent": "link_1",
      "length": 36,
      "angle": 10,
      "shape": { "type": "capsule", "width": 7, "role": "fg" },
      "end_effector": { "type": "claw", "role": "accent", "open_angle_deg": 28 }
    }
  ],
  "tracks": [
    {
      "type": "ik_2bone",
      "bones": ["link_1", "link_2"],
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

Fetch the authoritative Draft 2020-12 schema at any time:

```bash
kinestick schema
```

## Quick Reference: Shapes, Effectors & Tracks

### Shape Primitives (`bone.shape` / `prop.shape`)
| `type` | Key fields |
| --- | --- |
| `stroke` | `x0`, `y0`, `x1`, `y1`, `width` |
| `capsule` | `width`, `pad` |
| `tapered` | `w0`, `w1`, `bulge` |
| `rect` | `x`, `y`, `width`, `height`, `rx` |
| `truss` | `width`, `bays`, `bolts`, `diagonals`, `bolt_r`, `bolt_role`, `strut_role` |
| `circle` | `cx`, `cy`, `r` |
| `wedge` | `x0`, `y0`, `length`, `angle_deg`, `start_width` |
| `polygon` | `points` (array of `>= 3` `[x, y]` pairs) |
| `path` | `d` (SVG path string), `stroke_only` |
| `group` | `children` (layered array of child shapes) |

Common style/transform fields: `role` (`fg`, `dim`, `accent`, `muted`, `bg`, `floor`), `fill`, `stroke`, `stroke_width`, `opacity`, `offset`, `rotate`, `flip_y`, `class`.

### End Effectors (`bone.end_effector`)
| `type` | Description |
| --- | --- |
| `open` | Minimalist open paddle / hand |
| `flat` | 90-degree surface-press palm |
| `grip` | Closed rounded fist / handle wrap |
| `claw` | 2-jaw mechanical gripper (`open_angle_deg` in `[2, 65]`) |

### Animation Tracks (`tracks[]`)
- `fk`: `{ "type": "fk", "bone": "id", "target": "angle"|"origin", "keyframes": [{ "t", "angle"|"pos", "easing"? }] }`
- `ik_2bone`: `{ "type": "ik_2bone", "bones": ["b1", "b2"], "bend_sign": 1|-1, "keyframes": [{ "t", "target": [x, y], "easing"? }] }`
- `fabrik`: `{ "type": "fabrik", "bones": ["b1", "b2", ...], "anchor_root": true, "respect_limits": true, "keyframes": [{ "t", "target": [x, y], "easing"? }] }`
- `floor_pin`: `{ "type": "floor_pin", "bone": "root_id", "contact_bones": ["foot", "toe"], "clearance": 0.5 }`
- `effector_state`: `{ "type": "effector_state", "bone": "id", "keyframes": [{ "t", "state"?, "open_angle_deg"?, "easing"? }] }`
- `prop_attach`: `{ "type": "prop_attach", "prop": "id", "keyframes": [{ "t", "attached": true|false, "bone"?, "pos"?, "offset"?, "angle"?, "inherit_rotation"? }] }`

Shorthands: use `"mirror_of": "other_bone_id"` on a bone to inherit geometry/limits with default flipped `flip_y`, and `"clip_floor": true` to clip a bone (e.g., lamp light cone) cleanly at `floor_y`.

Supported `easing`: `linear`, `ease_in`, `ease_out`, `ease_in_out`, `smoothstep`, `hold`, `spline` (Catmull-Rom).

## Agent Self-Correction Loop

Always start from a template when helpful, query exact joint/prop coordinates before attaching props, and compile with `--validate --json`:

```bash
# Starter templates: robot-arm, walk-cycle, run-cycle, sit-to-stand, quadruped
kinestick init robot-arm -o spec.json

# Query exact world positions at attach/release times (zero guesswork)
kinestick inspect spec.json --t 0.16 --json

# Compile and validate (supports `-` piping and `--theme dark|light|blueprint|paper`)
kinestick compile spec.json -o out.svg --validate --json

# Zero-dependency SVG contact-sheet filmstrip & spec diff
kinestick sheet spec.json -o sheet.svg
kinestick diff old.json new.json --json

# Optional: generate a self-contained HTML viewer or run stdio MCP server
kinestick view spec.json -o viewer.html
kinestick mcp
```

1. **Exit code `0`:** Done. Deliver `out.svg` (all invariants and byte budget passed).
2. **Exit code `2`:** Spec shape/schema error (unknown key, wrong type, missing bone, cycle, invalid JSON). Read `diagnostics[0].detail`, fix the spec against `kinestick schema`, and re-run.
3. **Exit code `1`:** Semantic or SVG invariant violation. Fix every diagnostic using the table below and re-run.

## Error-Code Fix Table

| Code | Fix |
| --- | --- |
| `UNKNOWN_FIELD` | Remove the invented key; check `kinestick schema` for exact field names (`additionalProperties: false`). |
| `MISSING_PARENT` / `MISSING_BONE` / `MISSING_PROP` | Verify the referenced `id` exists in `bones[]` or `props[]`. |
| `BONE_CYCLE` | Break the `parent` loop so bones form a strict tree/DAG. |
| `VIEWBOX_CLIP` | Move root `origin` inward, shorten bones, adjust IK targets, or widen `viewbox`. |
| `FLOOR_PENETRATION` | Raise root `origin` or IK targets so bone/prop tips stay `<= floor_y`. |
| `IK_UNREACHABLE` | Move the IK/FABRIK `target` closer to the chain root (distance must be `<= sum(lengths)`), or lengthen bones. |
| `ROM_VIOLATION` | Adjust keyframes within `angle_limits`, or widen/remove `angle_limits` for hyper-flexible characters. |
| `LOOP_SEAM` | Match `t=1.0` keyframes to `t=0.0` so the loop wraps cleanly. |
| `PROP_TELEPORT` | Run `kinestick inspect spec.json --t <t> --json` and align resting prop `pos`/`angle` with the attached pose. |
| `SMIL_INVALID` | Re-emit via `kinestick compile` rather than hand-editing SMIL `keyTimes` or `<animateTransform>` tags. |
| `FILE_SIZE_BUDGET` | Reduce `samples` (e.g., `16–20`), simplify raw `path` strings, or pass `--max-bytes N` only if explicitly allowed. |

## Natural Motion Checklist (First-Try Quality)

Apply the core rules to every rig, then tune feel to organic vs. mechanical:

- **Always:**
  - Use **asymmetric timing** (avoid 50/50 sine waves).
  - Match **prop contact** with `kinestick inspect spec.json --t <t> --json` before `prop_attach` (prevents `PROP_TELEPORT`).
  - Set real **`angle_limits`** (and `respect_limits: true` on `fabrik`) so joints never fold impossibly.
  - Order **`layer`** carefully (background limbs `<` torso/body `<` held props `<` foreground limbs).
  - Inspect 4 key frames with `kinestick sheet spec.json -o sheet.svg` before finalizing.
- **Organic (humans, animals, plants):**
  - Use accurate limb geometry (e.g., quadrupeds have backward front elbows and 3-segment Z hindlimbs).
  - Ground with **`floor_pin`** so body bob emerges naturally from limb push-off.
  - Add **time-offset lag** on heads/wrists/tails, subtle spine pitch (`±2°–4°`), and `spline` easing on dense gait curves.
- **Mechanical (robot arms, engines, lamps):**
  - Use **crisp accel/decel** (`ease_in_out` or `smoothstep`) with **brief dwells** at pick/place—zero floppy lag.
  - Actuate end effectors **before** lifting (e.g., close `claw` jaws, wait a beat, then move).
  - Faster empty return strokes and slower loaded carries read as real mass and precision.

## Negative Examples (Do NOT Do These)

- **Do NOT invent unsupported fields** like `"color"`, `"easing_curve"`, `"ik"`, or `"keyframes"` on a bone—`spec.py` enforces strict `additionalProperties: false` with no silent coercion.
- **Do NOT pass booleans where numbers are expected** or strings like `"45"` for numeric fields.
- **Do NOT use `kinestick` for soft organic skinning, cloth simulation, or photorealistic rendering.** It is a rigid-body 2D vector rig compiler.
- **Do NOT hand-edit emitted SMIL `keyTimes` or omit static frame-0 `transform="..."` attributes**—Safari rejects invalid or empty SMIL tokens.
