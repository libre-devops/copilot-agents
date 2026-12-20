"""Check data against a JSON Schema, with the standard library only.

Covers the draft-07 keywords the rule and hunt schemas use: type, enum, const, required,
properties, additionalProperties, patternProperties, items, minItems, maxItems, uniqueItems,
minLength, maxLength, pattern, minimum, maximum, minProperties, maxProperties, anyOf, oneOf,
allOf, not and local $ref (#/$defs/... and #/definitions/...). Other keywords are ignored, so a
pass here is not a full schema validation.

Each problem comes back as (path, message), with a "did you mean" for a misspelt key. Keys that
are not plain names are shown quoted in paths, data nested more than 100 levels deep is refused, and
long strings are not matched against patterns, so hostile data cannot forge output or stall a check.
"""
from __future__ import annotations

import difflib
import re

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _is_type(value, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES.get(name, object))


def _resolve(root: dict, ref: str) -> dict:
    if not ref.startswith("#/"):
        return {}
    node = root
    for part in ref[2:].split("/"):
        node = node.get(part.replace("~1", "/").replace("~0", "~"), {})
    return node


MAX_DEPTH = 100
MAX_PATTERN_INPUT = 10_000
_PLAIN_KEY = re.compile(r"[A-Za-z0-9_$@-]{1,64}")


def _show(value) -> str:
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def _key(key) -> str:
    """A key as it appears in a path: bare when it is a plain name, quoted otherwise."""
    text = str(key)
    return text if _PLAIN_KEY.fullmatch(text) else _show(text)


def _unique_key(item) -> str:
    """A hashable form of a JSON value, equal for values JSON Schema treats as equal."""
    if isinstance(item, dict):
        return "{" + ",".join(sorted(f"{_unique_key(k)}:{_unique_key(v)}" for k, v in item.items())) + "}"
    if isinstance(item, list):
        return "[" + ",".join(_unique_key(v) for v in item) + "]"
    if isinstance(item, bool):
        return f"bool:{item}"
    if isinstance(item, float) and item.is_integer():
        item = int(item)
    return repr(item)


def validate(data, schema: dict, root: dict | None = None, path: str = "", depth: int = 0
             ) -> list[tuple[str, str]]:
    root = schema if root is None else root
    where = path or "(top)"
    if depth > MAX_DEPTH:
        return [(where, f"nested more than {MAX_DEPTH} levels deep")]
    if "$ref" in schema:
        return validate(data, _resolve(root, schema["$ref"]), root, path, depth + 1)
    errors: list[tuple[str, str]] = []

    kind = schema.get("type")
    if kind:
        kinds = kind if isinstance(kind, list) else [kind]
        if not any(_is_type(data, k) for k in kinds):
            return [(where, f"must be {' or '.join(kinds)}, not {type(data).__name__} {_show(data)}")]
    if "enum" in schema and data not in schema["enum"]:
        close = difflib.get_close_matches(str(data)[:200], [str(v) for v in schema["enum"]], n=1)
        hint = f": did you mean {close[0]}?" if close else ""
        return [(where, f"{_show(data)} is not one of {', '.join(map(str, schema['enum']))}{hint}")]
    if "const" in schema and data != schema["const"]:
        errors.append((where, f"must be {_show(schema['const'])}"))

    if isinstance(data, dict):
        for key in schema.get("required", []):
            if key not in data:
                errors.append((where, f"{key} is required"))
        props = schema.get("properties", {})
        patterns = schema.get("patternProperties", {})
        extra = schema.get("additionalProperties", True)
        for key, value in data.items():
            sub = f"{path}.{_key(key)}" if path else _key(key)
            matched = False
            if key in props:
                errors += validate(value, props[key], root, sub, depth + 1)
                matched = True
            for pattern, sub_schema in patterns.items():
                if re.search(pattern, str(key)[:MAX_PATTERN_INPUT]):
                    errors += validate(value, sub_schema, root, sub, depth + 1)
                    matched = True
            if matched:
                continue
            if extra is False:
                close = difflib.get_close_matches(str(key)[:200], list(props), n=1)
                hint = f": did you mean {close[0]}?" if close else ""
                errors.append((sub, f"is not a key here{hint}"))
            elif isinstance(extra, dict):
                errors += validate(value, extra, root, sub, depth + 1)
        if "minProperties" in schema and len(data) < schema["minProperties"]:
            errors.append((where, f"needs at least {schema['minProperties']} key(s)"))
        if "maxProperties" in schema and len(data) > schema["maxProperties"]:
            errors.append((where, f"takes at most {schema['maxProperties']} key(s)"))

    if isinstance(data, list):
        if "items" in schema and isinstance(schema["items"], dict):
            for index, item in enumerate(data):
                errors += validate(item, schema["items"], root, f"{path}[{index}]", depth + 1)
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append((where, f"needs at least {schema['minItems']} item(s)"))
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append((where, f"takes at most {schema['maxItems']} item(s)"))
        if schema.get("uniqueItems"):
            seen = set()
            for item in data:
                key = _unique_key(item)
                if key in seen:
                    errors.append((where, f"{_show(item)} is listed twice"))
                seen.add(key)

    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append((where, "must not be empty" if schema["minLength"] == 1
                           else f"needs at least {schema['minLength']} characters"))
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append((where, f"is {len(data)} characters; the limit is {schema['maxLength']}"))
        if "pattern" in schema and len(data) > MAX_PATTERN_INPUT:
            errors.append((where, f"is {len(data)} characters, too long to match {schema['pattern']}"))
        elif "pattern" in schema and not re.search(schema["pattern"], data):
            errors.append((where, f"{_show(data)} does not match {schema['pattern']}"))

    if _is_type(data, "number"):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append((where, f"must be at least {schema['minimum']}"))
        if "maximum" in schema and data > schema["maximum"]:
            errors.append((where, f"must be at most {schema['maximum']}"))

    for sub in schema.get("allOf", []):
        errors += validate(data, sub, root, path, depth + 1)
    if "anyOf" in schema:
        results = [validate(data, sub, root, path, depth + 1) for sub in schema["anyOf"]]
        if all(results):
            note = schema.get("description") or "matches none of the allowed shapes"
            errors.append((where, note if schema.get("description") else min(results, key=len)[0][1]))
    if "oneOf" in schema:
        results = [validate(data, sub, root, path, depth + 1) for sub in schema["oneOf"]]
        passing = sum(1 for r in results if not r)
        if passing == 0:
            errors += min(results, key=len)
        elif passing > 1:
            errors.append((where, "matches more than one of the allowed shapes"))
    if "not" in schema and not validate(data, schema["not"], root, path, depth + 1):
        errors.append((where, "matches a shape that is not allowed"))
    return errors
