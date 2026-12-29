"""Reusable ballistic & plyometric tempo curves (load -> takeoff -> flight -> post-contact absorb -> stick).

All helpers are pure stdlib, loop-safe (``t=0`` matches ``t=1``), and separate
mid-air trajectory from post-touchdown ground absorption so jumpers do not
appear to brake in mid-air.
"""

from __future__ import annotations

import math

from ..kinematics import ease_in_out


def tempo_plyo_broad_jump(t: float) -> dict[str, float]:
    """Return normalized phase weights for a 4-phase standing broad jump.

    Keys returned (all in ``[0, 1]``):
      - ``load``: countermovement hip/knee hinge and arm back-swing
      - ``takeoff``: explosive triple-extension drive
      - ``air``: vertical lift envelope (``0`` on ground, ``1`` at apex)
      - ``reach``: forward leg reach toward landing spot (completes before touchdown)
      - ``absorb``: post-touchdown ground absorption (strictly ``0`` until contact)
      - ``reset``: smooth return to starting stance
    """
    u_t = t % 1.0
    if u_t < 0.18:
        u = ease_in_out(u_t / 0.18)
        return {"load": u, "takeoff": 0.0, "air": 0.0, "reach": 0.0, "absorb": 0.0, "reset": 0.0}
    if u_t < 0.30:
        u = (u_t - 0.18) / 0.12
        e = 1.0 - (1.0 - u) ** 2.0
        return {"load": 1.0 - e, "takeoff": e, "air": 0.35 * e, "reach": 0.0, "absorb": 0.0, "reset": 0.0}
    if u_t < 0.52:
        u = (u_t - 0.30) / 0.22
        arc = math.sin(math.pi * u)
        lift = 0.35 + 0.65 * arc if u < 0.5 else (1.0 - ((u - 0.5) / 0.5) ** 1.6)
        reach = ease_in_out(min(1.0, u / 0.65))
        return {"load": 0.0, "takeoff": 1.0 - u, "air": max(0.0, lift), "reach": reach, "absorb": 0.0, "reset": 0.0}
    if u_t < 0.74:
        u = ease_in_out((u_t - 0.52) / 0.22)
        sink = math.sin(0.5 * math.pi * min(1.0, u * 1.45)) if u < 0.69 else 1.0
        return {"load": 0.0, "takeoff": 0.0, "air": 0.0, "reach": 1.0 - min(1.0, u * 2.5), "absorb": sink, "reset": 0.0}
    u = ease_in_out((u_t - 0.74) / 0.26)
    return {"load": 0.0, "takeoff": 0.0, "air": 0.0, "reach": 0.0, "absorb": 1.0 - u, "reset": u}


def tempo_plyo_hop_stick(t: float) -> dict[str, float]:
    """Return asymmetric phase weights for a single-leg hop-and-stick cycle."""
    u_t = t % 1.0
    if u_t < 0.14:
        u = ease_in_out(u_t / 0.14)
        return {"load": u, "air": 0.0, "absorb": 0.0, "reset": 0.0}
    if u_t < 0.36:
        u = (u_t - 0.14) / 0.22
        arc = math.sin(math.pi * u)
        return {"load": 1.0 - arc, "air": arc, "absorb": 0.0, "reset": 0.0}
    if u_t < 0.70:
        u = ease_in_out((u_t - 0.36) / 0.34)
        return {"load": 0.0, "air": 0.0, "absorb": min(1.0, u * 2.2), "reset": 0.0}
    u = ease_in_out((u_t - 0.70) / 0.30)
    return {"load": 0.0, "air": 0.0, "absorb": 1.0 - u, "reset": u}


def tempo_plyo_snap_down(t: float) -> dict[str, float]:
    """Return phase weights for a tall-to-athletic snap-down with crisp freeze hold."""
    u_t = t % 1.0
    if u_t < 0.14:
        return {"snap": 0.0, "hold": 0.0}
    if u_t < 0.28:
        u = (u_t - 0.14) / 0.14
        return {"snap": u * u * (3.0 - 2.0 * u), "hold": 0.0}
    if u_t < 0.72:
        return {"snap": 1.0, "hold": 1.0}
    if u_t < 0.94:
        return {"snap": 1.0 - ease_in_out((u_t - 0.72) / 0.22), "hold": 0.0}
    return {"snap": 0.0, "hold": 0.0}
