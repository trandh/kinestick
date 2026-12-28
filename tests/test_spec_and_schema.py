"""Tests for strict spec validation, Draft 2020-12 JSON Schema parity, and determinism."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kinestick.emit_smil import emit_svg
from kinestick.spec import SpecError, load_spec, rig_to_spec, spec_to_rig, validate_spec

ROOT = Path(__file__).resolve().parents[1]
SPECS_DIR = ROOT / "examples" / "specs"
SCHEMA_PATH = ROOT / "schemas" / "kinestick.schema.json"


def test_all_example_specs_pass_spec_and_jsonschema() -> None:
    spec_files = sorted(SPECS_DIR.glob("*.json"))
    assert len(spec_files) >= 6

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema = pytest.importorskip("jsonschema")
    validator_cls = jsonschema.Draft202012Validator
    validator_cls.check_schema(schema)
    schema_validator = validator_cls(schema)

    for sp in spec_files:
        raw = json.loads(sp.read_text(encoding="utf-8"))
        # Gate 1: stdlib shape gate
        validated = validate_spec(raw)
        # Gate 2: Draft 2020-12 JSON Schema parity
        schema_validator.validate(raw)
        # Round-trip rig_to_spec also satisfies schema & spec gate
        roundtripped = rig_to_spec(spec_to_rig(validated))
        validate_spec(roundtripped)
        schema_validator.validate(roundtripped)


def test_compiled_svgs_are_byte_for_byte_deterministic() -> None:
    for sp in sorted(SPECS_DIR.glob("*.json")):
        rig = spec_to_rig(load_spec(sp))
        first = emit_svg(rig)
        second = emit_svg(rig)
        assert first == second
        out_file = ROOT / "examples" / "out" / f"{sp.stem}.svg"
        if out_file.exists():
            assert out_file.read_text(encoding="utf-8") == first


@pytest.mark.parametrize(
    "bad_spec",
    [
        {"name": "Unknown", "bones": [{"id": "a", "length": 10}], "bogus": 1},
        {"name": "BoolLength", "bones": [{"id": "a", "length": True}]},
        {"name": "BadType", "bones": [{"id": "a", "length": "10"}]},
        {"name": "MissingParent", "bones": [{"id": "a", "length": 10, "parent": "ghost"}]},
        {
            "name": "Cycle",
            "bones": [
                {"id": "a", "length": 10, "parent": "b"},
                {"id": "b", "length": 10, "parent": "a"},
            ],
        },
        {
            "name": "BadRole",
            "bones": [{"id": "a", "length": 10, "shape": {"type": "capsule", "role": "neon"}}],
        },
    ],
)
def test_malformed_specs_rejected_without_coercion(bad_spec: dict[str, object]) -> None:
    with pytest.raises(SpecError):
        validate_spec(bad_spec)
