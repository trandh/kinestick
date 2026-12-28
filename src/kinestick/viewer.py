"""Single-file HTML live viewer generator for inspecting compiled kinestick SVGs.

Pure stdlib only. Generates a self-contained HTML page with live --ks-* theme
switching, play/pause toggle, bone/prop readout, and validation diagnostics.
"""

from __future__ import annotations

import html
import json
from typing import Any

from .rig import Rig


def build_viewer_html(
    rig: Rig,
    svg_text: str,
    diagnostics: list[dict[str, Any]] | None = None,
) -> str:
    """Return a self-contained HTML viewer document embedding the live SVG."""
    title = html.escape(rig.name)
    diags = diagnostics or []
    diag_json = json.dumps(diags, indent=2)
    bones_rows = "".join(
        f"<tr><td><code>{html.escape(b.id)}</code></td>"
        f"<td>{html.escape(b.parent or '-')}</td>"
        f"<td>{b.length:.1f}</td>"
        f"<td>{html.escape(str(b.angle_limits) if b.angle_limits else '-')}</td></tr>"
        for b in rig.bones
    )
    byte_size = len(svg_text.encode("utf-8"))
    status_label = "PASS" if not diags else f"{len(diags)} ISSUE(S)"
    status_color = "#22C55E" if not diags else "#EF4444"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — kinestick viewer</title>
<style>
  :root {{ --ks-bg: {rig.style.get("bg", "#14181F")}; --ks-fg: {rig.style.get("fg", "#EAECEF")}; --ks-dim: {rig.style.get("dim", "#7C8594")}; --ks-accent: {rig.style.get("accent", "#3B82F6")}; --ks-muted: {rig.style.get("muted", "#3A4252")}; --ks-floor: {rig.style.get("floor", "#2E3543")}; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0E1117; color: #E6EDF3; padding: 24px; }}
  .wrap {{ max-width: 960px; margin: 0 auto; display: grid; gap: 16px; }}
  header {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 1.25rem; }}
  .badge {{ font-size: 0.75rem; font-weight: 600; padding: 4px 10px; border-radius: 999px; background: {status_color}22; color: {status_color}; border: 1px solid {status_color}55; }}
  .stage {{ background: #161B22; border: 1px solid #30363D; border-radius: 12px; padding: 16px; display: flex; justify-content: center; }}
  .stage svg {{ width: 100%; max-width: 640px; height: auto; border-radius: 8px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; background: #161B22; border: 1px solid #30363D; border-radius: 10px; padding: 12px; }}
  button {{ background: #21262D; color: #E6EDF3; border: 1px solid #30363D; border-radius: 6px; padding: 6px 12px; cursor: pointer; font-weight: 600; }}
  button:hover {{ border-color: #58A6FF; }}
  label {{ font-size: 0.8rem; color: #9DA7B3; display: inline-flex; align-items: center; gap: 6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; background: #161B22; border: 1px solid #30363D; border-radius: 10px; overflow: hidden; }}
  th, td {{ text-align: left; padding: 8px 12px; border-bottom: 1px solid #21262D; }}
  th {{ color: #8B949E; font-weight: 600; }}
  pre {{ margin: 0; background: #161B22; border: 1px solid #30363D; border-radius: 10px; padding: 12px; font-size: 0.78rem; overflow: auto; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{title} <span style="color:#8B949E;font-weight:400;font-size:0.85rem">({byte_size} bytes &middot; {rig.dur:.2f}s &middot; {len(rig.bones)} bones)</span></h1>
    <span class="badge">{status_label}</span>
  </header>
  <div class="stage" id="stage">{svg_text}</div>
  <div class="controls">
    <button id="toggle">Pause</button>
    <label>FG <input type="color" id="c-fg" value="{rig.style.get("fg", "#EAECEF")}"></label>
    <label>Accent <input type="color" id="c-accent" value="{rig.style.get("accent", "#3B82F6")}"></label>
    <label>BG <input type="color" id="c-bg" value="{rig.style.get("bg", "#14181F")}"></label>
    <label>Floor <input type="color" id="c-floor" value="{rig.style.get("floor", "#2E3543")}"></label>
  </div>
  <table>
    <thead><tr><th>Bone</th><th>Parent</th><th>Length</th><th>ROM Limits</th></tr></thead>
    <tbody>{bones_rows}</tbody>
  </table>
  <pre>{html.escape(diag_json)}</pre>
</div>
<script>
const svg = document.querySelector('#stage svg');
const btn = document.getElementById('toggle');
let paused = false;
btn.onclick = () => {{
  paused = !paused;
  if (svg && svg.pauseAnimations) {{
    paused ? svg.pauseAnimations() : svg.unpauseAnimations();
  }}
  btn.textContent = paused ? 'Play' : 'Pause';
}};
for (const [id, token] of [['c-fg','--ks-fg'],['c-accent','--ks-accent'],['c-bg','--ks-bg'],['c-floor','--ks-floor']]) {{
  document.getElementById(id).oninput = (e) => {{
    document.documentElement.style.setProperty(token, e.target.value);
  }};
}}
</script>
</body>
</html>
"""
