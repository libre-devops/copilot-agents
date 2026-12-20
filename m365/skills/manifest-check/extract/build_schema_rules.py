#!/usr/bin/env python3
"""Derive the manifest-check allowlists and limits from the published JSON schemas.

Reads the declarative agent schema v1.9 and the Microsoft 365 app manifest schema v1.31, and
writes references/schema-rules.json: root keys, required keys, string and array limits, the
capability names with the keys each accepts, and the app manifest limits. Records each source
URL, the sha256 of what was read and the read date, so a later refresh shows what changed.

Usage (network needed):
    python extract/build_schema_rules.py [--read-date YYYY-MM-DD] [--da FILE] [--app FILE]

--da and --app read local copies instead of fetching.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

DA_URL = "https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json"
APP_URL = "https://developer.microsoft.com/json-schemas/teams/v1.31/MicrosoftTeams.schema.json"
OUT = Path(__file__).resolve().parent.parent / "references" / "schema-rules.json"


def read(url: str, local: str | None) -> bytes:
    if local:
        return Path(local).read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": "schema-rules-extractor"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def limits(node: dict) -> dict:
    out = {}
    for key, name in (("minLength", "min"), ("maxLength", "max"), ("minItems", "min"),
                      ("maxItems", "max")):
        if key in node:
            out[name] = node[key]
    return out


def keys_of(node: dict) -> list[str]:
    names = node.get("propertyNames", {})
    if "enum" in names:
        return list(names["enum"])
    return list(node.get("properties", {}))


def declarative(schema: dict) -> dict:
    defs = schema["$defs"]
    props = schema["properties"]
    out = {
        "version": props["version"]["const"],
        "required": schema["required"],
        "root_keys": schema["propertyNames"]["enum"],
        "strings": {k: limits(v) for k, v in props.items()
                    if v.get("type") == "string" and limits(v)},
        "arrays": {k: limits(v) for k, v in props.items() if v.get("type") == "array"},
        "disclaimer_text": limits(defs["disclaimer"]["properties"]["text"]),
        "conversation_starter_keys": keys_of(defs["conversation-starter"]),
        "action_keys": keys_of(defs["action-object"]),
        "agent_skill_key_pattern": defs["agent-skill-object"]["propertyNames"]["pattern"],
        "agent_skill_folder": limits(defs["agent-skill-object"]["properties"]["folder"]),
        "behavior_override_keys": keys_of(defs["behavior-overrides"]),
        "default_response_modes": [],
        "capabilities": {},
    }
    mode = defs["behavior-overrides"]["properties"].get("default_response_mode", {})
    out["default_response_modes"] = list(mode.get("enum", []))
    for name, node in defs["capabilities"].items():
        const = node.get("properties", {}).get("name", {}).get("const")
        if not const:
            continue
        arrays = {}
        for key, prop in node.get("properties", {}).items():
            if prop.get("type") == "array":
                arrays[key] = limits(prop)
        out["capabilities"][const] = {"definition": name, "keys": keys_of(node), "arrays": arrays,
                                      "required": node.get("required", [])}
    return out


def app(schema: dict) -> dict:
    props = schema["properties"]
    agents = props["copilotAgents"]["properties"]["declarativeAgents"]
    return {
        "manifest_version": props["manifestVersion"]["const"],
        "required": schema["required"],
        "root_keys": sorted(props),
        "additional_properties": schema.get("additionalProperties", True),
        "name": {k: v["maxLength"] for k, v in props["name"]["properties"].items()},
        "description": {k: v["maxLength"] for k, v in props["description"]["properties"].items()
                        if "maxLength" in v},
        "developer_required": props["developer"]["required"],
        "developer_name": props["developer"]["properties"]["name"]["maxLength"],
        "declarative_agents": limits(agents),
        "agent_skills": limits(props["agentSkills"]),
        "url_pattern": schema["definitions"]["anyHttpUrl"]["pattern"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    parser.add_argument("--da")
    parser.add_argument("--app")
    args = parser.parse_args()
    da_bytes = read(DA_URL, args.da)
    app_bytes = read(APP_URL, args.app)
    rules = {
        "read": args.read_date,
        "extracted_by": "m365/skills/manifest-check/extract/build_schema_rules.py",
        "sources": [
            {"name": "Declarative agent manifest schema v1.9", "url": DA_URL,
             "sha256": hashlib.sha256(da_bytes).hexdigest()},
            {"name": "Microsoft 365 app manifest schema v1.31", "url": APP_URL,
             "sha256": hashlib.sha256(app_bytes).hexdigest()},
        ],
        "declarative_agent": declarative(json.loads(da_bytes)),
        "app_manifest": app(json.loads(app_bytes)),
    }
    OUT.write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
