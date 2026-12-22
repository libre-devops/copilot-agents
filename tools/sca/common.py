"""Paths, errors, placeholder patterns and the profile view shared by render, lint and package."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

PLATFORM = "security-copilot"
AGENTS_DIR = Path("security-copilot") / "agents"
SOP_DIR = Path("security-copilot") / "sop"
PROMPTBOOKS_DIR = Path("security-copilot") / "promptbooks"
PROMPTBOOKS_OUT = "promptbooks"  # beside the agent folders in a rendered tree, so never an agent id
DATASETS_DIR = Path("datasets")
DATASET_TESTS_DIR = DATASETS_DIR / "tests"
SCHEMA_DIR = Path("schema")
MANIFEST_SCHEMA = SCHEMA_DIR / "security-copilot-manifest.schema.json"
DATASET_SCHEMA = SCHEMA_DIR / "dataset.schema.json"
KQL_TESTS_SCHEMA = SCHEMA_DIR / "kql-tests.schema.json"
PROMPTBOOK_SCHEMA = SCHEMA_DIR / "promptbook.schema.json"
PROFILE_SCHEMA = SCHEMA_DIR / "profile.schema.json"
DEFAULT_PROFILE = "default"
MANIFEST_NAME = "AgentManifest.yaml"
GUIDE_NAME = "BUILD-GUIDE.md"

# Render-time placeholders. Anything else in double braces is the platform's own ({{Input}}).
FILE_RE = re.compile(r"^\{\{\s*file:\s*([^{}]+?)\s*\}\}$")
FILE_ANY_RE = re.compile(r"\{\{\s*file:")
FILE_INLINE_RE = re.compile(r"\{\{\s*file:\s*([^{}]+?)\s*\}\}")
PROFILE_RE = re.compile(r"\{\{\s*profile\.([A-Za-z0-9_.\-]+)\s*\}\}")
PROFILE_WHOLE_RE = re.compile(r"^\{\{\s*profile\.([A-Za-z0-9_.\-]+)\s*\}\}$")
DATASET_RE = re.compile(r"\{\{\s*dataset:\s*([A-Za-z0-9_\-]+)\s*\}\}")
LIST_RE = re.compile(r"\{\{\s*list:\s*([A-Za-z0-9_\-]+)\s*\}\}")
NOT_CONFIGURED_RE = re.compile(r"\{\{\s*not_configured\s*\}\}")
PLATFORM_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
REPO_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*(?:file:|profile\.|dataset:|list:|not_configured|if\s+(?:not\s+)?skill:)"
)

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.\-]+)?(?:\+[0-9A-Za-z.\-]+)?$"
)
DASHES = {"\u2013": "en dash", "\u2014": "em dash"}

SENTINEL_SETTINGS = ("TenantId", "SubscriptionId", "ResourceGroupName", "WorkspaceName")
NEUTRAL = "neutral"  # a reference list of literal values runs on any target

SECURITY_COPILOT_DEFAULTS: dict[str, Any] = {"cadence_seconds": {}, "max_items": 5}
DEFAULT_BACKEND = ["defender", "sentinel"]


class ScaError(Exception):
    """A Security Copilot agent or dataset cannot be rendered as written."""


def read_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ScaError(f"{path}: not valid YAML: {exc}") from None


def rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def agent_ids(root: Path) -> list[str]:
    base = root / AGENTS_DIR
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if (p / "agent.yaml").is_file())


def platform_dir(path: Path) -> Path:
    """A folder to write packages into: `<x>/security-copilot` as given, else `<x>/security-copilot`."""
    path = Path(path)
    return path if path.name == PLATFORM else path / PLATFORM


def rendered_root(path: Path) -> Path:
    """A folder to read rendered agents from: the folder itself, or its `security-copilot` child
    when it has one (so `rendered/` works as well as `rendered/security-copilot/`)."""
    path = Path(path)
    if path.name != PLATFORM and (path / PLATFORM).is_dir():
        return path / PLATFORM
    return path


def profile_view(profile: dict) -> dict:
    """The profile with the Security Copilot defaults filled in. Never mutates the caller's dict."""
    view = copy.deepcopy(profile or {})
    if not isinstance(view.get("security_copilot"), dict):
        raise ScaError(
            f"profile {view.get('id', '?')!r} has no security_copilot block "
            "(descriptor_prefix, publisher, product, cadence_seconds, max_items)"
        )
    sc = view["security_copilot"]
    for key, value in SECURITY_COPILOT_DEFAULTS.items():
        if sc.get(key) is None:
            sc[key] = copy.deepcopy(value)
    if not sc.get("publisher"):
        sc["publisher"] = (view.get("publisher") or {}).get("name")
    for key in ("descriptor_prefix", "publisher", "product"):
        if not sc.get(key) or not isinstance(sc[key], str):
            raise ScaError(f"profile {view.get('id', '?')!r}: security_copilot.{key} is required")
    if re.search(r"[\s/,\\?#@]", sc["descriptor_prefix"]):
        raise ScaError(
            f"profile {view.get('id', '?')!r}: security_copilot.descriptor_prefix "
            f"{sc['descriptor_prefix']!r} may not contain whitespace or any of / , \\ ? # @"
        )
    if not isinstance(sc["cadence_seconds"], dict):
        raise ScaError(f"profile {view.get('id', '?')!r}: security_copilot.cadence_seconds is a map")
    view.setdefault("id", DEFAULT_PROFILE)
    if view.get("backend") is None:
        view["backend"] = list(DEFAULT_BACKEND)
    if view.get("datasets") is None:
        view["datasets"] = {}
    if view.get("lists") is None:
        view["lists"] = {}
    return view


def lookup(view: dict, dotted: str, where: str) -> Any:
    """`profile.<dotted>` from the profile view. A missing per-agent cadence is 0 (off)."""
    node: Any = view
    for part in dotted.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
            continue
        if dotted.startswith("security_copilot.cadence_seconds.") and dotted.count(".") == 2:
            return 0
        raise ScaError(f"{where}: the profile has no value for profile.{dotted}")
    if isinstance(node, (dict, list)):
        raise ScaError(f"{where}: profile.{dotted} is a {type(node).__name__}, not a single value")
    return node


def substitute_profile(text: str, view: dict, where: str) -> Any:
    """Replace every {{profile.x}}. A value that is only the placeholder keeps the profile's type."""
    whole = PROFILE_WHOLE_RE.match(text)
    if whole:
        return lookup(view, whole.group(1), where)
    return PROFILE_RE.sub(lambda m: str(lookup(view, m.group(1), where)), text)


def load_profile(root: Path, name: str) -> dict:
    """Load profiles/<name>.yaml for the command line. tools/render.py passes its own loaded dict."""
    path = root / "profiles" / f"{name}.yaml"
    if not path.is_file():
        raise ScaError(f"profile {name!r} not found at {rel(path, root)}")
    profile = read_yaml(path) or {}
    schema = root / PROFILE_SCHEMA
    if schema.is_file():
        import json

        from jsonschema import Draft7Validator

        problems = sorted(
            Draft7Validator(json.loads(schema.read_text(encoding="utf-8"))).iter_errors(profile),
            key=lambda e: list(e.path),
        )
        if problems:
            first = problems[0]
            where = "/".join(str(p) for p in first.path) or "<root>"
            raise ScaError(f"profile {name!r} fails {rel(schema, root)} at {where}: {first.message}")
    profile["id"] = name
    return profile
