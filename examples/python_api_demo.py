"""Minimal Python API example using the robotics preset."""

from __future__ import annotations

from pathlib import Path

from kinestick import Track, emit_svg, validate_rig, validate_svg
from kinestick.presets.robotics import build_planar_arm_rig


def main() -> None:
    tracks = [
        Track(
            type="fabrik",
            bones=("link_1", "link_2", "link_3"),
            keyframes=(
                {"t": 0.0, "target": [140.0, 118.0], "easing": "ease_in_out"},
                {"t": 0.5, "target": [128.0, 66.0], "easing": "ease_in_out"},
                {"t": 1.0, "target": [140.0, 118.0], "easing": "ease_in_out"},
            ),
        )
    ]
    rig = build_planar_arm_rig(name="Demo Planar Arm", tracks=tracks)
    svg = emit_svg(rig)
    issues = validate_rig(rig) + validate_svg(svg)
    if issues:
        raise SystemExit(f"Validation failed: {issues}")
    out_path = Path("demo_arm.svg")
    out_path.write_text(svg, encoding="utf-8")
    print(f"Wrote {out_path} ({len(svg.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
