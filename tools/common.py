"""Shared paths, profile loading, schema validation and text rules for the tools in this folder.

The scripts in tools/ run as scripts (`uv run tools/render.py`), so this module is imported as a
sibling, the same way `make_icons` is. Anything two tools need to agree on lives here: where output
goes, how a profile is loaded and validated, which schema validates which file, the house text
rules, the store text policy and the licence tier of a capability set.
"""
from __future__ import annotations

import functools
import importlib
import json
import re
import sys
import unicodedata
import uuid
from pathlib import Path

import yaml
from jsonschema import Draft7Validator, validators
from jsonschema.exceptions import ValidationError

ROOT = Path(__file__).resolve().parent.parent
M365 = ROOT / "m365"
FRAGMENTS = M365 / "fragments"
SKILLS = M365 / "skills"
KNOWLEDGE = M365 / "knowledge"
SECURITY_COPILOT = ROOT / "security-copilot"
SC_AGENTS = SECURITY_COPILOT / "agents"
RENDERED = ROOT / "rendered"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
ASSETS = ROOT / "assets"
PROFILES = ROOT / "profiles"
SCHEMA = ROOT / "schema"
MS_SCHEMA = SCHEMA / "microsoft"
DEFAULT_PROFILE = "default"

M365_PLATFORM = "m365"
SC_PLATFORM = "security-copilot"
PLATFORMS = (M365_PLATFORM, SC_PLATFORM)

# Microsoft 365 editions. The edition is the folder an agent lives in, m365/<edition>/agents/<id>/,
# and its rendered output goes to <output>/<edition>/<id>/. Premium is the main line, for users
# with a Microsoft 365 Copilot licence; Basic is Copilot Chat without one. See docs/editions.md.
PREMIUM = "premium"
BASIC = "basic"
EDITIONS = (PREMIUM, BASIC)
# The licence tiers each edition may declare. A Premium agent always declares `licence`; a Basic
# agent declares what its capabilities need, and that must not be `licence`.
EDITION_TIERS = {PREMIUM: ("licence",), BASIC: ("none", "payg")}

# Microsoft 365 build modes, the profile's m365.mode. A store package goes to many organisations, so
# it carries no tenant values; an org package is one organisation's own catalogue (line of business).
# See docs/editions.md.
STORE = "store"
ORG = "org"
M365_MODES = (STORE, ORG)

# Each scope kind in the profile's m365.scopes, the capability it fills and the node it fills, in
# the declarative agent 1.9 shapes. The purposes under each kind are listed once, in
# schema/profile.schema.json (see scope_purposes).
SCOPE_KINDS = {
    "sharepoint": ("OneDriveAndSharePoint", "items_by_url"),
    "connectors": ("GraphConnectors", "connections"),
    "teams": ("TeamsMessages", "urls"),
    "mailboxes": ("Email", "group_mailboxes"),
}
# Copilot agent validation guidelines, "Action and knowledge source", both Must fix (updated
# 18 December 2026, read 20 December 2026). A package for many organisations leaves the nodes of
# these capabilities empty, so it reaches all the data each user can reach...
VALIDATION_GUIDELINES_URL = (
    "https://learn.microsoft.com/en-us/microsoftteams/platform/concepts/deploy-and-publish/"
    "appsource/prepare/review-copilot-validation-guidelines"
)
SCOPED_CAPABILITIES = ("Email", "TeamsMessages", "Meetings", "OneDriveAndSharePoint", "GraphConnectors")
# ...and these are for line of business (one organisation's own catalogue) only.
LOB_ONLY_CAPABILITIES = ("Dataverse", "EmbeddedKnowledge", "ScenarioModels")
LOB_ONLY_PROPERTIES = ("sensitivity_label",)
# Scope limits. Teams urls and group mailboxes are in the 1.9 schema; meetings only in the 1.9
# reference (https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/
# declarative-agent-manifest-1.9, updated 30 November 2026), and the schema does not enforce it.
SCOPE_LIMITS = {
    ("TeamsMessages", "urls"): 5,
    ("Email", "group_mailboxes"): 25,
    ("Meetings", "items_by_id"): 5,
}

DA_VERSION = "v1.9"
DA_SCHEMA_URL = "https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json"
APP_MANIFEST_VERSION = "1.31"
APP_SCHEMA_URL = "https://developer.microsoft.com/json-schemas/teams/v1.31/MicrosoftTeams.schema.json"
PLUGIN_VERSION = "v2.4"

# Vendored schema for each (kind, declared version). A rendered file that declares a version with no
# vendored schema is an error: it cannot be checked, so it cannot ship.
SCHEMA_FILES = {
    ("declarative-agent", "v1.9"): MS_SCHEMA / "declarative-agent-1.9.schema.json",
    ("app-manifest", "1.31"): MS_SCHEMA / "app-manifest-1.31.schema.json",
    ("plugin", "v2.4"): MS_SCHEMA / "plugin-2.4.schema.json",
}
PROFILE_SCHEMA = SCHEMA / "profile.schema.json"
M365_AGENT_SCHEMA = SCHEMA / "m365-agent.schema.json"

SECURITY_COPILOT_DEFAULTS = {"product": "Copilot Agents", "cadence_seconds": {}, "max_items": 5}
DEFAULT_BACKEND = ["defender", "sentinel"]
PERCEPTION_DEFAULTS = {"agent_tag": "Agent"}
TRIAGE_DEFAULTS = {"min_alert_age_minutes": 15}


class ProfileError(Exception):
    """A profile is missing, malformed or fails its schema."""


# --------------------------------------------------------------------------------------------------
# Schema validation
# --------------------------------------------------------------------------------------------------

def _pattern(validator, pattern, instance, schema):  # noqa: ANN001 (jsonschema keyword signature)
    """Draft 7 `pattern`, tolerant of regex syntax Python cannot compile.

    The app manifest 1.31 schema has one pattern with a Unicode property class (`\\p{L}`), which
    Python's `re` does not support. Rather than crash, report that the pattern was not checked.
    """
    if not validator.is_type(instance, "string"):
        return
    try:
        matched = re.search(pattern, instance)
    except re.error:
        yield ValidationError(
            f"pattern {pattern!r} uses syntax Python cannot check, so this value was not checked"
        )
        return
    if not matched:
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


SafeDraft7Validator = validators.extend(Draft7Validator, {"pattern": _pattern})


@functools.cache
def validator_for(path: Path) -> Draft7Validator:
    """A Draft 7 validator for a schema file.

    Microsoft's schemas declare draft-04 but use `const` and `propertyNames`, which a Draft 4
    validator ignores. Draft 7 enforces them. See schema/microsoft/README.md.
    """
    return SafeDraft7Validator(json.loads(path.read_text(encoding="utf-8-sig")))


def schema_errors(path: Path, instance: object) -> list[str]:
    """Every schema violation as `pointer: message`, sorted by location."""
    found = []
    for issue in validator_for(path).iter_errors(instance):
        pointer = "/".join(str(p) for p in issue.absolute_path) or "(root)"
        found.append((pointer, issue.message))
    return [f"{pointer}: {message}" for pointer, message in sorted(found)]


# --------------------------------------------------------------------------------------------------
# Profiles
# --------------------------------------------------------------------------------------------------

def edition_agents_dir(edition: str) -> Path:
    return M365 / edition / "agents"


def m365_agents() -> dict[str, str]:
    """Every Microsoft 365 agent id and its edition.

    An id is unique across editions, because it names the rendered folder, the package and the
    derived app id. A Basic counterpart of a Premium agent is `<id>-basic`.
    """
    found: dict[str, str] = {}
    for edition in EDITIONS:
        base = edition_agents_dir(edition)
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            if not (path / "agent.yaml").is_file():
                continue
            if path.name in found:
                raise ProfileError(
                    f"agent id {path.name!r} is in both m365/{found[path.name]}/agents/ and "
                    f"m365/{edition}/agents/. Ids are unique across editions: name the Basic one "
                    f"{path.name}-basic."
                )
            found[path.name] = edition
    return dict(sorted(found.items()))


def m365_agent_ids() -> list[str]:
    return list(m365_agents())


def m365_agent_dir(agent_id: str) -> Path:
    """The source folder of a Microsoft 365 agent, m365/<edition>/agents/<id>/."""
    return edition_agents_dir(m365_agents()[agent_id]) / agent_id


def sc_agent_ids() -> list[str]:
    if not SC_AGENTS.is_dir():
        return []
    return sorted(p.name for p in SC_AGENTS.iterdir() if (p / "agent.yaml").is_file())


def profile_names() -> list[str]:
    return sorted(p.stem for p in PROFILES.glob("*.yaml"))


def knowledge_sources() -> dict[str, dict]:
    """m365/knowledge/sources.yaml, by file name."""
    path = KNOWLEDGE / "sources.yaml"
    if not path.is_file():
        return {}
    sources = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("sources", [])
    return {source["name"]: source for source in sources}


# A knowledge source whose licence is not confirmed for redistribution: fetched into the gitignored
# m365/knowledge/local/ for an organisation's own use, never committed and never in rendered/.
UNCONFIRMED_LICENCE = "unconfirmed"


@functools.cache
def scope_purposes() -> dict[str, tuple[str, ...]]:
    """The purposes under each scope kind, read from schema/profile.schema.json: the one list."""
    schema = json.loads(PROFILE_SCHEMA.read_text(encoding="utf-8"))
    kinds = schema["properties"]["m365"]["properties"]["scopes"]["properties"]
    return {kind: tuple(body["properties"]) for kind, body in kinds.items()}


def m365_defaults() -> dict:
    """The m365 block a profile without one gets: store mode, every scope empty, nothing embedded."""
    return {
        "mode": STORE,
        "scopes": {
            kind: {purpose: [] for purpose in purposes} for kind, purposes in scope_purposes().items()
        },
        "embed_knowledge": False,
    }


def scope_error(capability: str, scope: str) -> str | None:
    """Why a capability's `scope: <kind>.<purpose>` is wrong, or None when it is right."""
    kind, _, purpose = scope.partition(".")
    if kind not in SCOPE_KINDS:
        return f"scope {scope!r}: no scope kind {kind!r}. Kinds: {', '.join(SCOPE_KINDS)}"
    owner = SCOPE_KINDS[kind][0]
    if capability != owner:
        return f"scope {scope!r} is a {kind} scope, which belongs on {owner}, not {capability}"
    purposes = scope_purposes()[kind]
    if purpose not in purposes:
        return (
            f"scope {scope!r}: no purpose {purpose!r} under m365.scopes.{kind} in "
            f"schema/profile.schema.json. Purposes: {', '.join(purposes)}"
        )
    return None


def apply_profile_defaults(profile: dict) -> dict:
    """Fill the optional sections, so every consumer can rely on every key being present.

    A profile written before the Security Copilot half existed has none of these keys and must
    still render, so each default is the conservative one: schedules off, five items per fetch,
    Defender then Sentinel, the Perception "Agent" tag, a 15 minute triage delay, every dataset on
    its default adapter, no reference lists.
    """
    profile.setdefault("app_ids", {})
    profile.setdefault("agent_overrides", {})
    profile.setdefault("module_sources", {})
    sc = profile.setdefault("security_copilot", {})
    brand = str(profile.get("tokens", {}).get("brand_name") or profile["publisher"]["name"])
    sc.setdefault("descriptor_prefix", re.sub(r"[^A-Za-z0-9]", "", brand) or "Custom")
    sc.setdefault("publisher", profile["publisher"]["name"])
    for key, value in SECURITY_COPILOT_DEFAULTS.items():
        sc.setdefault(key, json.loads(json.dumps(value)))
    profile.setdefault("backend", list(DEFAULT_BACKEND))
    for section, defaults in (("perception", PERCEPTION_DEFAULTS), ("triage", TRIAGE_DEFAULTS)):
        block = profile.setdefault(section, {})
        for key, value in defaults.items():
            block.setdefault(key, json.loads(json.dumps(value)))
    profile.setdefault("datasets", {})
    profile.setdefault("lists", {})
    m365 = profile.setdefault("m365", {})
    defaults = m365_defaults()
    m365.setdefault("mode", defaults["mode"])
    m365.setdefault("embed_knowledge", defaults["embed_knowledge"])
    scopes = m365.setdefault("scopes", {})
    for kind, purposes in defaults["scopes"].items():
        block = scopes.setdefault(kind, {})
        for purpose in purposes:
            block.setdefault(purpose, [])
    return profile


def load_profile(name: str) -> dict:
    """Load a profile, validate it against schema/profile.schema.json, and fill the defaults."""
    path = PROFILES / f"{name}.yaml"
    if not path.is_file():
        raise ProfileError(
            f"profile {name!r} not found at profiles/{name}.yaml. "
            f"Available: {', '.join(profile_names())}. Run `just new-profile {name}` to create it."
        )
    try:
        profile = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ProfileError(f"profile {name!r}: not valid YAML: {exc}") from None
    if not isinstance(profile, dict):
        raise ProfileError(f"profile {name!r}: expected a mapping at the top level")

    problems = schema_errors(PROFILE_SCHEMA, profile)
    if problems:
        detail = "\n  ".join(problems)
        raise ProfileError(f"profile {name!r} fails schema/profile.schema.json:\n  {detail}")

    if profile.get("id") != name:
        raise ProfileError(
            f"profile {name!r}: id is {profile.get('id')!r}, expected {name!r} (the file name)"
        )
    try:
        uuid.UUID(str(profile["app_id_namespace"]))
    except ValueError:
        raise ProfileError(f"profile {name!r}: app_id_namespace must be a GUID") from None

    m365 = profile.get("m365") or {}
    if m365.get("embed_knowledge") and m365.get("mode", STORE) != ORG:
        raise ProfileError(
            f"profile {name!r}: m365.embed_knowledge needs m365.mode: org. Embedded files are line of "
            f"business only, so a store package cannot carry them (Copilot agent validation "
            f"guidelines, Must fix: {VALIDATION_GUIDELINES_URL})."
        )

    known = set(m365_agent_ids())
    for agent_id in profile.get("agent_overrides") or {}:
        if agent_id not in known:
            raise ProfileError(
                f"profile {name!r}: agent_overrides names {agent_id!r}, which is not a Microsoft 365 "
                f"agent. Known agents: {', '.join(sorted(known))}"
            )
    return apply_profile_defaults(profile)


def output_dir(profile_id: str, platform: str, *, test_mode: bool = False) -> Path:
    """Where a platform's rendered output goes for a profile.

    The default profile renders into the committed rendered/ tree; every other profile into
    gitignored build/<profile>/. Test mode (Security Copilot KQL with canonical tables) renders into
    build/test/<profile>/.
    """
    if test_mode:
        return BUILD / "test" / profile_id
    if profile_id == DEFAULT_PROFILE:
        return RENDERED / platform
    return BUILD / profile_id / platform


def dist_dir(profile_id: str) -> Path:
    return DIST / profile_id


# --------------------------------------------------------------------------------------------------
# Security Copilot tooling (tools/sca/, built separately)
# --------------------------------------------------------------------------------------------------

SCA_MISSING = "Security Copilot tooling not present (tools/sca/), so the Security Copilot half was skipped."


def load_sca():  # noqa: ANN201 (a module or None)
    """Import tools/sca/ if this checkout has it, else None.

    The Microsoft 365 half must keep working on its own, so a checkout without the Security Copilot
    tooling renders, lints and packages the Microsoft 365 agents and says what it skipped.
    """
    tools = str(Path(__file__).resolve().parent)
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        return importlib.import_module("sca")
    except ModuleNotFoundError as exc:
        if exc.name == "sca":
            return None
        raise


# --------------------------------------------------------------------------------------------------
# Text rules
# --------------------------------------------------------------------------------------------------

DASHES = (("\u2014", "em dash"), ("\u2013", "en dash"))


def dash_findings(text: str) -> list[str]:
    """House rule: no em dashes or en dashes anywhere."""
    found = []
    for char, label in DASHES:
        index = text.find(char)
        if index >= 0:
            found.append(f"{label} at line {text[:index].count(chr(10)) + 1}")
    return found


# Marketplace certification policy 1140.9 (checked 20 December 2026,
# https://learn.microsoft.com/en-us/legal/marketplace/certification-policies): descriptions,
# instructions and conversation starters hold no instructional phrases, no URLs, no emoji and no
# hidden characters. Markdown is allowed in instructions. The phrases the policy lists are errors.
POLICY_PHRASES = re.compile(
    r"\b(if the user says|ignore|delete|reset|new instructions|answer in bold"
    r"|do not print anything)\b",
    re.I,
)
# Other forms of the same verbs ("deleting", "ignored") are not in the policy text, but read the same
# to a reviewer, so they are warnings.
POLICY_WORD_FORMS = re.compile(
    r"\b(ignor(?:es|ed|ing)|delet(?:es|ed|ing|ion|ions)|reset(?:s|ting))\b", re.I
)
POLICY_URL = re.compile(
    r"(?:\bhttps?://\S+|\bwww\.\S+|\b(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|gov|uk|microsoft|azure|cloud)\b/\S*)",
    re.I,
)
EMOJI_RANGES = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2B00, 0x2BFF), (0xFE00, 0xFE0F))
ALLOWED_CONTROLS = {"\n", "\r", "\t"}


def policy_warnings(text: str) -> list[str]:
    """Word forms of the policy's phrases, which the policy does not list but a reviewer may flag."""
    return [
        f"word form {match.group(0)!r} of a listed phrase ({_context(text, match.start())})"
        for match in POLICY_WORD_FORMS.finditer(text)
    ]


def policy_findings(text: str) -> list[str]:
    """Everything in `text` that marketplace policy 1140.9 forbids, one message per finding."""
    found: list[str] = []
    for match in POLICY_PHRASES.finditer(text):
        found.append(f"instructional phrase {match.group(0)!r} ({_context(text, match.start())})")
    for match in POLICY_URL.finditer(text):
        found.append(f"URL {match.group(0).rstrip('`.,)')!r}")
    for index, char in enumerate(text):
        point = ord(char)
        if any(low <= point <= high for low, high in EMOJI_RANGES):
            found.append(f"emoji U+{point:04X} ({_context(text, index)})")
        elif char not in ALLOWED_CONTROLS and unicodedata.category(char) in ("Cf", "Cc", "Co"):
            found.append(f"hidden character U+{point:04X} ({_context(text, index)})")
    return found


def _context(text: str, index: int) -> str:
    snippet = " ".join(text[max(0, index - 30) : index + 30].split())
    return f"near {snippet!r}"


# --------------------------------------------------------------------------------------------------
# Licence tier
# --------------------------------------------------------------------------------------------------

# From the prerequisites licensing table (https://learn.microsoft.com/en-us/plugins/prerequisites,
# updated 17 December 2026, read 20 December 2026):
#   none     a Copilot Chat user with no licence and no metering can use it
#   payg     needs pay-as-you-go metering or a Microsoft 365 Copilot licence
#   licence  needs a Microsoft 365 Copilot licence; metering does not unlock it
# Custom actions (API and MCP plugins) are in the "none" row.
TIERS = ("none", "payg", "licence")
CAPABILITY_TIERS = {
    "WebSearch": "none",
    "CodeInterpreter": "none",
    "GraphicArt": "none",
    "OneDriveAndSharePoint": "payg",
    "GraphConnectors": "payg",
    "Dataverse": "payg",
    "EmbeddedKnowledge": "payg",
    "Email": "licence",
    "People": "licence",
    "TeamsMessages": "licence",
    "Meetings": "licence",
}


def licence_tier(declarative_agent: dict) -> tuple[str, list[str]]:
    """The licence tier a declarative agent needs, and notes on anything the table does not list.

    One licence-only capability shuts unlicensed users out of the whole agent, so the tier is the
    highest of its capabilities. A capability the licensing table does not list (EmailActions,
    MeetingActions, Fabric, ScenarioModels on 20 December 2026) counts as licence-only, the
    conservative reading, and is reported.
    """
    tier = "none"
    notes = []
    for cap in declarative_agent.get("capabilities", []):
        name = cap.get("name", "")
        needs = CAPABILITY_TIERS.get(name)
        if needs is None:
            needs = "licence"
            notes.append(
                f"capability {name} is not in Microsoft's licensing table, so it is treated as licence-only"
            )
        if TIERS.index(needs) > TIERS.index(tier):
            tier = needs
    return tier, notes


def mode_findings(declarative_agent: dict, mode: str) -> list[str]:
    """Errors for a rendered declarative agent under the profile's build mode.

    Store: every node of Email, TeamsMessages, Meetings, OneDriveAndSharePoint and GraphConnectors
    is empty, and no line of business capability or property is used. Org: the scope limits.
    """
    found = []
    rule = f"Copilot agent validation guidelines, Must fix: {VALIDATION_GUIDELINES_URL}"
    for cap in declarative_agent.get("capabilities", []) or []:
        name = cap.get("name", "?")
        if mode == STORE:
            if name in SCOPED_CAPABILITIES:
                filled = sorted(k for k, v in cap.items() if k != "name" and v not in (None, [], {}, ""))
                for node in filled:
                    found.append(
                        f"{name}.{node} is filled, and a store package leaves the nodes of "
                        f"{', '.join(SCOPED_CAPABILITIES)} empty ({rule}). Build your own "
                        "catalogue with m365.mode: org in the profile."
                    )
            if name in LOB_ONLY_CAPABILITIES:
                found.append(
                    f"{name} is for line of business only, so a store package cannot use it ({rule}). "
                    "Build your own catalogue with m365.mode: org in the profile."
                )
        else:
            for (owner, node), limit in SCOPE_LIMITS.items():
                count = len(cap.get(node) or []) if name == owner else 0
                if count > limit:
                    found.append(f"{name}.{node} has {count} entries, the limit is {limit}")
    if mode == STORE:
        for prop in LOB_ONLY_PROPERTIES:
            if prop in declarative_agent:
                found.append(
                    f"{prop} is for line of business only, so a store package cannot use it ({rule})"
                )
    return found


TIER_TEXT = {
    "none": "works for Copilot Chat users with no Microsoft 365 Copilot licence and no metering",
    "payg": "needs pay-as-you-go metering or a Microsoft 365 Copilot licence",
    "licence": "needs a Microsoft 365 Copilot licence for every user",
}


def edition_tier_findings(edition: str, declared: str | None, computed: str) -> tuple[list[str], list[str]]:
    """Errors and notes for an agent's declared licence tier, by edition.

    Premium agents declare `licence` whatever their capabilities compute to: the edition is for
    licensed users, and a lower computed tier only means the agent uses no Premium-only feature yet.
    Basic agents must declare exactly what their capabilities need, and never `licence`.
    """
    errs: list[str] = []
    notes: list[str] = []
    allowed = EDITION_TIERS[edition]
    if declared is None:
        errs.append(f"licence_tier is not declared; a {edition} agent declares {' or '.join(allowed)}")
    elif declared not in allowed:
        errs.append(
            f"licence_tier is {declared!r}, but a {edition} agent declares {' or '.join(allowed)}"
        )
    elif edition == PREMIUM and computed != "licence":
        notes.append(f"uses no Premium-only feature (its capabilities alone need {computed!r})")
    elif edition == BASIC and declared != computed:
        errs.append(
            f"licence_tier is declared {declared!r} but the capabilities make it {computed!r}. One "
            "capability that needs more makes the whole agent need it."
        )
    return errs, notes
