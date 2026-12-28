"""Offline contact-sheet previewer with graceful degradation when no rasterizer is installed.

Pure stdlib wrapper. Detects optional backends (cairosvg, rsvg-convert, inkscape) and
returns a structured JSON-friendly status dict instead of failing with an import error.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any


def detect_rasterizer() -> str | None:
    """Return the first available SVG-to-PNG rasterizer backend, or None."""
    if importlib.util.find_spec("cairosvg") is not None:
        return "cairosvg"
    for cmd in ("rsvg-convert", "inkscape"):
        if shutil.which(cmd) is not None:
            return cmd
    return None


def render_preview(
    svg_path: Path,
    out_png: Path,
    *,
    width: int = 480,
    height: int = 320,
) -> dict[str, Any]:
    """Render an SVG file to a PNG preview using an optional rasterizer if available.

    Returns a structured result dict suitable for CLI `--json` output.
    """
    backend = detect_rasterizer()
    if backend is None:
        return {
            "ok": False,
            "backend": None,
            "svg": str(svg_path),
            "output": str(out_png),
            "hint": (
                "No optional SVG rasterizer is installed. Install one such as "
                "`pip install cairosvg`, `rsvg-convert`, or `inkscape` to generate PNG previews."
            ),
        }

    out_png.parent.mkdir(parents=True, exist_ok=True)
    if backend == "cairosvg":
        import cairosvg  # type: ignore[import-not-found]

        cairosvg.svg2png(
            url=str(svg_path),
            write_to=str(out_png),
            output_width=width,
            output_height=height,
        )
    elif backend == "rsvg-convert":
        subprocess.run(
            [
                "rsvg-convert",
                "-w",
                str(width),
                "-h",
                str(height),
                "-o",
                str(out_png),
                str(svg_path),
            ],
            check=True,
        )
    elif backend == "inkscape":
        subprocess.run(
            [
                "inkscape",
                str(svg_path),
                f"--export-width={width}",
                f"--export-height={height}",
                f"--export-filename={out_png}",
            ],
            check=True,
        )

    return {
        "ok": True,
        "backend": backend,
        "svg": str(svg_path),
        "output": str(out_png),
        "bytes": out_png.stat().st_size if out_png.exists() else 0,
    }
