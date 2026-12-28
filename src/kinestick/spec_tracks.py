"""Keyframe track validation helpers for kinestick JSON specs."""

from __future__ import annotations

from typing import Any

from .shapes import EFFECTOR_TYPES


def validate_track(tr: Any, path: str, bone_ids: set[str], prop_ids: set[str]) -> None:
    from .spec import SpecError, _check_easing, _check_keys, _check_vec2, _is_int, _is_number

    if not isinstance(tr, dict):
        raise SpecError("Track must be an object", path=path)
    ttype = tr.get("type")
    if ttype == "fk":
        _check_keys(tr, frozenset({"type", "bone", "target", "angle_space", "keyframes"}), path)
        bid = tr.get("bone")
        if not isinstance(bid, str) or bid not in bone_ids:
            raise SpecError(f"Unknown bone '{bid}'", path=f"{path}.bone", code="MISSING_BONE")
        target = tr.get("target", "angle")
        if target not in ("angle", "origin"):
            raise SpecError("target must be 'angle' or 'origin'", path=f"{path}.target")
        if "angle_space" in tr and tr["angle_space"] not in ("world", "local"):
            raise SpecError("angle_space must be 'world' or 'local'", path=f"{path}.angle_space")
        kfs = tr.get("keyframes")
        if not isinstance(kfs, list) or not kfs:
            raise SpecError("keyframes must be a non-empty array", path=f"{path}.keyframes")
        for i, kf in enumerate(kfs):
            kp = f"{path}.keyframes[{i}]"
            if not isinstance(kf, dict):
                raise SpecError("Keyframe must be an object", path=kp)
            _check_keys(kf, frozenset({"t", "angle", "pos", "easing"}), kp)
            _check_kf_t(kf, kp)
            if target == "origin":
                if "pos" not in kf:
                    raise SpecError("origin FK keyframe requires 'pos'", path=kp)
                _check_vec2(kf["pos"], f"{kp}.pos")
            else:
                if "angle" not in kf or not _is_number(kf["angle"]):
                    raise SpecError("angle FK keyframe requires numeric 'angle'", path=kp)
            if "easing" in kf:
                _check_easing(kf["easing"], f"{kp}.easing")

    elif ttype == "ik_2bone":
        _check_keys(tr, frozenset({"type", "bones", "bend_sign", "soft_limit", "keyframes"}), path)
        bs = tr.get("bones")
        if (
            not isinstance(bs, list)
            or len(bs) != 2
            or not all(isinstance(b, str) and b in bone_ids for b in bs)
        ):
            raise SpecError("ik_2bone requires exactly 2 existing bone ids", path=f"{path}.bones")
        if "bend_sign" in tr and tr["bend_sign"] not in (-1, 1):
            raise SpecError("bend_sign must be -1 or 1", path=f"{path}.bend_sign")
        if "soft_limit" in tr and (
            not _is_number(tr["soft_limit"]) or not (0.0 <= float(tr["soft_limit"]) <= 1.0)
        ):
            raise SpecError("soft_limit must be in [0, 1]", path=f"{path}.soft_limit")
        _check_target_kfs(tr.get("keyframes"), f"{path}.keyframes")

    elif ttype == "fabrik":
        _check_keys(
            tr,
            frozenset(
                {"type", "bones", "anchor_root", "tol", "max_iter", "respect_limits", "keyframes"}
            ),
            path,
        )
        bs = tr.get("bones")
        if (
            not isinstance(bs, list)
            or len(bs) < 2
            or not all(isinstance(b, str) and b in bone_ids for b in bs)
        ):
            raise SpecError("fabrik requires at least 2 existing bone ids", path=f"{path}.bones")
        for bk in ("anchor_root", "respect_limits"):
            if bk in tr and not isinstance(tr[bk], bool):
                raise SpecError(f"{bk} must be a boolean", path=f"{path}.{bk}")
        if "tol" in tr and (not _is_number(tr["tol"]) or float(tr["tol"]) <= 0):
            raise SpecError("tol must be > 0", path=f"{path}.tol")
        if "max_iter" in tr and (not _is_int(tr["max_iter"]) or not (1 <= tr["max_iter"] <= 100)):
            raise SpecError("max_iter must be an integer in [1, 100]", path=f"{path}.max_iter")
        _check_target_kfs(tr.get("keyframes"), f"{path}.keyframes")

    elif ttype == "floor_pin":
        _check_keys(tr, frozenset({"type", "bone", "contact_bones", "clearance"}), path)
        bid = tr.get("bone")
        if not isinstance(bid, str) or bid not in bone_ids:
            raise SpecError(f"Unknown bone '{bid}'", path=f"{path}.bone", code="MISSING_BONE")
        cbs = tr.get("contact_bones")
        if (
            not isinstance(cbs, list)
            or not cbs
            or not all(isinstance(c, str) and c in bone_ids for c in cbs)
        ):
            raise SpecError(
                "floor_pin requires non-empty contact_bones list of existing bone ids",
                path=f"{path}.contact_bones",
            )
        if "clearance" in tr and not _is_number(tr["clearance"]):
            raise SpecError("clearance must be a finite number", path=f"{path}.clearance")

    elif ttype == "effector_state":
        _check_keys(tr, frozenset({"type", "bone", "keyframes"}), path)
        bid = tr.get("bone")
        if not isinstance(bid, str) or bid not in bone_ids:
            raise SpecError(f"Unknown bone '{bid}'", path=f"{path}.bone", code="MISSING_BONE")
        kfs = tr.get("keyframes")
        if not isinstance(kfs, list) or not kfs:
            raise SpecError("keyframes must be a non-empty array", path=f"{path}.keyframes")
        for i, kf in enumerate(kfs):
            kp = f"{path}.keyframes[{i}]"
            if not isinstance(kf, dict):
                raise SpecError("Keyframe must be an object", path=kp)
            _check_keys(kf, frozenset({"t", "state", "open_angle_deg", "easing"}), kp)
            _check_kf_t(kf, kp)
            if "state" in kf and kf["state"] not in EFFECTOR_TYPES:
                raise SpecError(f"Invalid effector state '{kf['state']}'", path=f"{kp}.state")
            if "open_angle_deg" in kf and (
                not _is_number(kf["open_angle_deg"])
                or not (2.0 <= float(kf["open_angle_deg"]) <= 65.0)
            ):
                raise SpecError("open_angle_deg must be in [2, 65]", path=f"{kp}.open_angle_deg")
            if "easing" in kf:
                _check_easing(kf["easing"], f"{kp}.easing")

    elif ttype == "prop_attach":
        _check_keys(tr, frozenset({"type", "prop", "keyframes"}), path)
        pid = tr.get("prop")
        if not isinstance(pid, str) or pid not in prop_ids:
            raise SpecError(f"Unknown prop '{pid}'", path=f"{path}.prop", code="MISSING_PROP")
        kfs = tr.get("keyframes")
        if not isinstance(kfs, list) or not kfs:
            raise SpecError("keyframes must be a non-empty array", path=f"{path}.keyframes")
        for i, kf in enumerate(kfs):
            kp = f"{path}.keyframes[{i}]"
            if not isinstance(kf, dict):
                raise SpecError("Keyframe must be an object", path=kp)
            _check_keys(
                kf,
                frozenset({"t", "attached", "bone", "pos", "angle", "offset", "inherit_rotation"}),
                kp,
            )
            _check_kf_t(kf, kp)
            if not isinstance(kf.get("attached"), bool):
                raise SpecError("attached must be a boolean", path=f"{kp}.attached")
            if "bone" in kf and (not isinstance(kf["bone"], str) or kf["bone"] not in bone_ids):
                raise SpecError(f"Unknown bone '{kf['bone']}'", path=f"{kp}.bone")
            if "pos" in kf:
                _check_vec2(kf["pos"], f"{kp}.pos")
            if "offset" in kf:
                _check_vec2(kf["offset"], f"{kp}.offset")
            if "angle" in kf and not _is_number(kf["angle"]):
                raise SpecError("angle must be a finite number", path=f"{kp}.angle")
            if "inherit_rotation" in kf and not isinstance(kf["inherit_rotation"], bool):
                raise SpecError("inherit_rotation must be a boolean", path=f"{kp}.inherit_rotation")
    elif ttype == "shadow":
        _check_keys(tr, frozenset({"type", "keyframes"}), path)
        kfs = tr.get("keyframes")
        if not isinstance(kfs, list) or not kfs:
            raise SpecError("keyframes must be a non-empty array", path=f"{path}.keyframes")
        for i, kf in enumerate(kfs):
            kp = f"{path}.keyframes[{i}]"
            if not isinstance(kf, dict):
                raise SpecError("Keyframe must be an object", path=kp)
            _check_keys(kf, frozenset({"t", "cx", "rx", "opacity", "easing"}), kp)
            _check_kf_t(kf, kp)
            for k in ("cx", "rx", "opacity"):
                if k in kf and not _is_number(kf[k]):
                    raise SpecError(f"{k} must be a finite number", path=f"{kp}.{k}")
            if "easing" in kf:
                _check_easing(kf["easing"], f"{kp}.easing")
    else:
        raise SpecError(
            f"Invalid track type '{ttype}'. Expected fk, ik_2bone, fabrik, effector_state, prop_attach, floor_pin, or shadow",
            path=f"{path}.type",
        )


def _check_kf_t(kf: dict[str, Any], kp: str) -> None:
    from .spec import SpecError, _is_number

    if "t" not in kf or not _is_number(kf["t"]) or not (0.0 <= float(kf["t"]) <= 1.0):
        raise SpecError("Keyframe t must be a number in [0, 1]", path=f"{kp}.t")


def _check_target_kfs(kfs: Any, path: str) -> None:
    from .spec import SpecError, _check_easing, _check_keys, _check_vec2

    if not isinstance(kfs, list) or not kfs:
        raise SpecError("keyframes must be a non-empty array", path=path)
    for i, kf in enumerate(kfs):
        kp = f"{path}[{i}]"
        if not isinstance(kf, dict):
            raise SpecError("Keyframe must be an object", path=kp)
        _check_keys(kf, frozenset({"t", "target", "easing"}), kp)
        _check_kf_t(kf, kp)
        if "target" not in kf:
            raise SpecError("IK/FABRIK keyframe requires 'target'", path=kp)
        _check_vec2(kf["target"], f"{kp}.target")
        if "easing" in kf:
            _check_easing(kf["easing"], f"{kp}.easing")
