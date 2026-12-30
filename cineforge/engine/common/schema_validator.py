"""Lightweight JSON Schema Draft 2020-12 validator with optional jsonschema delegation."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


SCHEMAS_DIR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "viral-edit-intelligence"
    / "schemas"
)


class SchemaValidationError(ValueError):
    """Raised when a document violates a CINEFORGE JSON Schema."""

    def __init__(self, schema_name: str, errors: list[str]) -> None:
        self.schema_name = schema_name
        self.errors = errors
        message = f"Schema validation failed for {schema_name}: " + "; ".join(errors)
        super().__init__(message)


def load_schema(schema_name: str) -> dict[str, Any]:
    path = Path(schema_name)
    if not path.is_absolute():
        if not schema_name.endswith(".json"):
            schema_name = f"{schema_name}.schema.json"
        path = SCHEMAS_DIR / schema_name
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Only local JSON pointer refs are supported, got: {ref}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def _validate_node(
    instance: Any,
    schema: dict[str, Any],
    root: dict[str, Any],
    path: str,
    errors: list[str],
) -> None:
    if "$ref" in schema:
        target = _resolve_ref(schema["$ref"], root)
        _validate_node(instance, target, root, path, errors)
        return

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}, got {instance!r}")

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")

    if "type" in schema:
        expected_types = schema["type"]
        if isinstance(expected_types, str):
            expected_types = [expected_types]
        if not any(_matches_type(instance, t) for t in expected_types):
            errors.append(
                f"{path}: expected type {expected_types}, got {type(instance).__name__}"
            )
            return

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: string longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: string {instance!r} does not match pattern {schema['pattern']!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if schema.get("uniqueItems"):
            serialized = [json.dumps(item, sort_keys=True) for item in instance]
            if len(serialized) != len(set(serialized)):
                errors.append(f"{path}: array items must be unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                _validate_node(item, item_schema, root, f"{path}[{idx}]", errors)

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required property {req!r}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in properties:
                _validate_node(val, properties[key], root, f"{path}.{key}", errors)
            elif additional is False:
                errors.append(f"{path}: unexpected property {key!r}")
            elif isinstance(additional, dict):
                _validate_node(val, additional, root, f"{path}.{key}", errors)


def validate_against_schema(
    instance: Any,
    schema_name: str,
    *,
    raise_on_error: bool = False,
) -> list[str]:
    """Validate an object against one of the CINEFORGE JSON schemas."""
    schema = load_schema(schema_name)
    errors: list[str] = []

    try:
        import jsonschema  # type: ignore

        validator = jsonschema.Draft202012Validator(schema)
        for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.path)):
            loc = "$" + "".join(
                f"[{p}]" if isinstance(p, int) else f".{p}" for p in err.path
            )
            errors.append(f"{loc}: {err.message}")
    except ImportError:
        _validate_node(instance, schema, schema, "$", errors)

    if raise_on_error and errors:
        raise SchemaValidationError(schema_name, errors)
    return errors
