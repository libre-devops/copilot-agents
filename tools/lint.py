#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6", "jsonschema>=4.21"]
# ///
"""Lint a rendered tree: Microsoft 365 agents here, Security Copilot agents through tools/sca/.

Microsoft 365, in layers, because no single one is sufficient:

1. Structure: every rendered file validates against the vendored Microsoft schema for its declared
   version (declarative agent v1.9, app manifest 1.31, API plugin v2.4), as Draft 7. The schemas
   declare draft-04 but use `const` and `propertyNames`, which a Draft 4 validator skips.
2. Semantics the schemas do not express: one capability of each type, WebSearch URL shape, embedded
   files, icon sizes, the app manifest pointing at files that exist, agent skills (the Agent Skills
   rules and Microsoft's limits), and the licence tier the agent's edition allows.
3. Store text policy 1140.9 as errors: none of the listed instructional phrases, URLs, emoji or
   hidden characters in names, descriptions, instructions or starters, and at least three
   conversation starters, each depends_on naming a capability the agent declares. Other word forms
   of the listed phrases are warnings. One name: the app manifest short name, the declarative agent
   name and any plugin's name_for_human are identical.
4. Build mode, from the profile's m365.mode (Copilot agent validation guidelines, Must fix). Store:
   every node of Email, TeamsMessages, Meetings, OneDriveAndSharePoint and GraphConnectors is empty,
   and Dataverse, EmbeddedKnowledge, ScenarioModels and sensitivity_label are absent (line of
   business only). Org: the scope limits (Teams urls 5, group mailboxes 25, meetings 5).
5. House rules: no em or en dashes, instruction headroom reported.
6. Brand leakage: for a profile other than the default, any default token value that the profile
   changed but that still appears in the output.

Usage:
    uv run tools/lint.py                     # the default profile, everything under rendered/
    uv run tools/lint.py --profile acme      # build/acme/
    uv run tools/lint.py --platform m365
    uv run tools/lint.py rendered/m365/premium/terraform-author

Exit codes: 0 clean (warnings allowed), 1 errors, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

import rebrand
import yaml

import common
import skills as skill_rules
from common import BASIC, DEFAULT_PROFILE, M365_PLATFORM, ROOT, SC_PLATFORM, SCHEMA_FILES, SKILLS

MAX_INSTRUCTIONS = 8000
WARN_INSTRUCTIONS = 7600  # 95 percent of the cap, leaving 400 characters of buffer
# The agent's one name is also the app manifest short name (30), and Agent Builder's Name field
# allows 30, where the declarative agent schema allows 100.
MAX_BUILDER_NAME = 30
MIN_STARTERS = 3  # Copilot agent validation guidelines: at least three working starters
EMBEDDED_SUFFIXES = {".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".pdf"}
MAX_EMBEDDED_BYTES = 1_048_576
# Dependency names that contain the brand (the ldo command, libre-devops-helpers): the same list
# rebrand keeps as written, so they are not brand leakage either.
DEPENDENCY_NAMES = re.compile("|".join(rebrand.PROTECTED))
# App icons (https://learn.microsoft.com/en-us/microsoftteams/platform/concepts/design/
# design-teams-app-icon-store-appbar): colour 192 x 192, outline 32 x 32 white on transparent.
ICON_SIZES = {"color": (192, 192), "outline": (32, 32)}
# Every skill records where its data came from (references/sources.md: file, source, licence, date,
# sha256, changes) and its SKILL.md `license` names MIT for the code and each data licence, for
# example "MIT; data CC BY 4.0, see references/sources.md". Warnings while the skills catch up
# (review of 20 December 2026); set True to make them errors.
SKILL_LICENCE_ERRORS = False
DATA_LICENCES = {
    "CC BY 4.0": re.compile(r"\bCC[ -]?BY\b", re.IGNORECASE),
    "MPL 2.0": re.compile(r"\bMPL\b"),
    "Apache 2.0": re.compile(r"\bApache\b"),
}

errors: list[str] = []
warnings: list[str] = []
infos: list[str] = []


def error(where: str, message: str) -> None:
    errors.append(f"{where}: {message}")


def warn(where: str, message: str) -> None:
    warnings.append(f"{where}: {message}")


def info(where: str, message: str) -> None:
    infos.append(f"{where}: {message}")


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        error(rel(path), f"invalid JSON: {exc}")
        return None


def validate(path: Path, kind: str, version: str, document: dict) -> None:
    schema = SCHEMA_FILES.get((kind, version))
    if schema is None:
        known = sorted(v for k, v in SCHEMA_FILES if k == kind)
        error(rel(path), f"{kind} version {version!r} has no vendored schema (vendored: {', '.join(known)})")
        return
    for problem in common.schema_errors(schema, document):
        error(rel(path), f"schema {kind} {version}: {problem}")


def policy(where: str, field: str, text: str) -> None:
    for finding in common.policy_findings(text):
        error(where, f"store policy 1140.9: {field}: {finding}")
    for finding in common.policy_warnings(text):
        warn(where, f"store policy 1140.9: {field}: {finding}")


def declared_tier(agent_id: str, profile: dict) -> str | None:
    override = (profile.get("agent_overrides") or {}).get(agent_id, {})
    if override.get("licence_tier"):
        return override["licence_tier"]
    if agent_id not in common.m365_agents():
        return None
    source = common.m365_agent_dir(agent_id) / "agent.yaml"
    if not source.is_file():
        return None
    spec = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    return spec.get("licence_tier")


def lint_declarative_agent(path: Path, profile: dict) -> None:
    where = rel(path)
    manifest = load_json(path)
    if manifest is None:
        return
    validate(path, "declarative-agent", str(manifest.get("version")), manifest)

    # The 1.9 schema rejects unknown root keys through propertyNames (Draft 7 only). Kept as its own
    # check for the clearer message.
    allowed = set(common.validator_for(SCHEMA_FILES[("declarative-agent", "v1.9")]).schema["properties"])
    for key in sorted(set(manifest) - allowed - {"$schema"}):
        error(where, f"unrecognised root property {key!r}, which invalidates the whole document")

    # `instructions` is optional in the 1.9 schema and What's new, Required in the 1.9 reference
    # table. An agent with no instructions has no behaviour, so this repository requires them.
    instructions = manifest.get("instructions")
    if not instructions:
        error(where, "instructions is missing or empty")
    else:
        used = len(instructions)
        if used > MAX_INSTRUCTIONS:
            error(where, f"instructions {used} characters, over the {MAX_INSTRUCTIONS} cap")
        elif used >= WARN_INSTRUCTIONS:
            warn(where, f"instructions {used}/{MAX_INSTRUCTIONS}, under 5 percent headroom left")

    for field in ("instructions", "description", "name"):
        for finding in common.dash_findings(manifest.get(field) or ""):
            error(where, f"{finding} in {field}, house style forbids it")

    for field in ("name", "description", "instructions"):
        policy(where, field, manifest.get(field) or "")
    starters = manifest.get("conversation_starters") or []
    for number, starter in enumerate(starters, 1):
        text = f"{starter.get('title', '')}\n{starter.get('text', '')}"
        policy(where, f"conversation starter {number}", text)
    declared = {cap.get("name") for cap in manifest.get("capabilities", []) or []}
    for number, starter in enumerate(starters, 1):
        for dependency in starter.get("depends_on", []) or []:
            kind, ident = dependency.get("name"), dependency.get("id")
            if kind != "capabilities":
                error(
                    where,
                    f"conversation starter {number} depends_on name is {kind!r}, it must be "
                    "'capabilities'",
                )
            elif ident not in declared:
                error(
                    where,
                    f"conversation starter {number} depends on {ident}, which the agent does not declare, "
                    "so the starter never shows",
                )
    if len(starters) < MIN_STARTERS:
        error(
            where,
            f"{len(starters)} conversation starters, store review wants at least {MIN_STARTERS} that work",
        )

    seen: set[str] = set()
    for cap in manifest.get("capabilities", []):
        name = cap.get("name", "?")
        if name in seen:
            error(where, f"capability {name} declared more than once")
        seen.add(name)
        if name == "WebSearch":
            for site in cap.get("sites", []):
                url = site.get("url", "")
                if "?" in url:
                    error(where, f"WebSearch site carries a query string: {url}")
                segments = [s for s in url.split("://", 1)[-1].split("/")[1:] if s]
                if len(segments) > 2:
                    error(where, f"WebSearch site has {len(segments)} path segments, max 2: {url}")
        if name == "EmbeddedKnowledge":
            for entry in cap.get("files", []):
                filename = entry.get("file", "")
                target = path.parent / filename
                if Path(filename).suffix.lower() not in EMBEDDED_SUFFIXES:
                    error(where, f"embedded file type not supported: {filename}")
                if not target.is_file():
                    error(where, f"embedded file not present in the package: {filename}")
                elif target.stat().st_size > MAX_EMBEDDED_BYTES:
                    error(where, f"embedded file over 1 MB: {filename}")

    for message in common.mode_findings(manifest, profile["m365"]["mode"]):
        error(where, message)

    name = manifest.get("name") or ""
    if len(name) > MAX_BUILDER_NAME:
        error(
            where,
            f"name is {len(name)} characters. It is also the app manifest short name, which allows "
            f"{MAX_BUILDER_NAME}, and Agent Builder's Name field allows the same.",
        )

    agent_id = path.parent.name
    edition = path.parent.parent.name
    if edition not in common.EDITIONS:
        error(where, f"not under an edition folder ({', '.join(common.EDITIONS)})")
        edition = common.PREMIUM
    tier, notes = common.licence_tier(manifest)
    for note in notes:
        warn(where, note)
    tier_errors, tier_notes = common.edition_tier_findings(
        edition, declared_tier(agent_id, profile), tier
    )
    for message in tier_errors:
        error(where, message)
    for message in tier_notes:
        info(where, message)
    if edition == BASIC and manifest.get("agent_skills"):
        error(where, "skills in a Basic agent are not supported yet, see docs/editions.md")

    lint_agent_skills(path, manifest)
    for action in manifest.get("actions", []) or []:
        plugin = path.parent / str(action.get("file", ""))
        if plugin.is_file():
            document = load_json(plugin)
            if document is not None:
                validate(plugin, "plugin", str(document.get("schema_version")), document)
                human = document.get("name_for_human")
                if human is not None and human != name:
                    error(
                        rel(plugin),
                        f"name_for_human {human!r} differs from the agent name {name!r}; the "
                        "validation guidelines require them to be identical",
                    )
        else:
            error(where, f"action points at a missing plugin file: {action.get('file')}")


def lint_agent_skills(path: Path, manifest: dict) -> None:
    where = rel(path)
    agent_dir = path.parent
    folders = []
    for entry in manifest.get("agent_skills", []) or []:
        folder = str(entry.get("folder", ""))
        if "\\" in folder or "../" in folder or folder.startswith("/"):
            error(where, f"agent_skills folder {folder!r} must be relative, with forward slashes and no ../")
            continue
        target = (agent_dir / folder).resolve()
        if not target.is_dir():
            error(where, f"agent_skills folder {folder!r} is not in the package")
            continue
        folders.append(target)
        skill_errors, skill_warnings = skill_rules.check_skill(target, packaged=True)
        for message in skill_errors:
            error(where, f"skill {message}")
        for message in skill_warnings:
            warn(where, f"skill {message}")
    for message in skill_rules.check_agent_skills(agent_dir.name, folders):
        error(where, message)
    present = agent_dir / "skills"
    if present.is_dir():
        listed = {f.name for f in folders}
        for extra in sorted(p.name for p in present.iterdir() if p.name not in listed):
            error(where, f"skills/{extra} is in the package but not listed in agent_skills")


def png_header(path: Path) -> tuple[int, int, int] | None:
    """(width, height, colour type) from a PNG's IHDR chunk, or None if it is not a PNG."""
    data = path.read_bytes()[:33]
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height, data[25]


def lint_app_manifest(path: Path) -> None:
    where = rel(path)
    app = load_json(path)
    if app is None:
        return
    validate(path, "app-manifest", str(app.get("manifestVersion")), app)

    agents = app.get("copilotAgents", {}).get("declarativeAgents", [])
    if len(agents) != 1:
        error(where, f"{len(agents)} declarative agents declared, exactly one is supported")
    for entry in agents:
        if not (path.parent / entry.get("file", "")).is_file():
            error(where, f"declarativeAgents points at a missing file: {entry.get('file')}")
    if "agentSkills" in app:
        error(
            where,
            "agentSkills registers Copilot Chat skills, a different surface. Agent skills belong in "
            "declarativeAgent.json agent_skills.",
        )

    for icon, (width, height) in ICON_SIZES.items():
        filename = app.get("icons", {}).get(icon)
        if not filename:
            error(where, f"icons.{icon} is missing, the package will fail validation")
            continue
        target = path.parent / filename
        if not target.is_file():
            error(where, f"icons.{icon} points at a missing file: {filename}")
            continue
        header = png_header(target)
        if header is None:
            error(where, f"icons.{icon} is not a PNG: {filename}")
        elif header[:2] != (width, height):
            error(where, f"icons.{icon} is {header[0]}x{header[1]}, it must be {width}x{height}")
        elif icon == "outline" and header[2] not in (4, 6):
            error(where, "icons.outline has no alpha channel; it must be white on transparent")

    da_path = path.parent / "declarativeAgent.json"
    if da_path.is_file():
        try:
            da_name = json.loads(da_path.read_text(encoding="utf-8")).get("name")
        except json.JSONDecodeError:
            da_name = None
        short = app.get("name", {}).get("short")
        if da_name is not None and short != da_name:
            error(
                where,
                f"name.short {short!r} differs from the declarative agent name {da_name!r}; the "
                "validation guidelines require them to be identical",
            )
    for field, limit in (("short", 30), ("full", 100)):
        value = app.get("name", {}).get(field, "")
        if len(value) > limit:
            error(where, f"name.{field} is {len(value)} characters, the limit is {limit}")
        policy(where, f"name.{field}", value)
    for field, limit in (("short", 80), ("full", 4000)):
        value = app.get("description", {}).get(field, "")
        if len(value) > limit:
            error(where, f"description.{field} is {len(value)} characters, the limit is {limit}")
        policy(where, f"description.{field}", value)
    description = app.get("description", {})
    if description.get("short") and description.get("short") == description.get("full"):
        error(where, "description.short and description.full must differ")

    # Publishing to an organisation's app catalog rejects a 0.x version with VersionHasMajorLessThan1.
    version = str(app.get("version", ""))
    if version.startswith("0"):
        warn(
            where,
            f"app version {version!r} starts with 0. Publishing to an org app catalog rejects that "
            "(VersionHasMajorLessThan1). Set package.version to 1.0.0 or higher in the profile.",
        )


def licence_cells(sources_md: str) -> list[str]:
    """The licences a skill's sources.md says it ships: the Licence cell of each table row, links
    reduced to their text.

    A cell names its licence first ("CC BY 4.0, (c) Microsoft"), so only its start is read: one
    starting otherwise ("Not confirmed: the page names ... (CC BY 4.0)") ships no licensed text.
    A row whose Changes cell starts with "Facts" or says "no text kept" kept only facts, which carry
    no licence, so it is left out."""
    cells: list[str] = []
    header: list[str] | None = None
    for line in sources_md.splitlines():
        if not line.startswith("|"):
            header = None
            continue
        row = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if header is None:
            header = [cell.lower() for cell in row]
            continue
        if set(line) <= set("|-: ") or "licence" not in header:
            continue
        cell = dict(zip(header, row, strict=False))
        changes = cell.get("changes", "")
        if changes.lower().startswith("facts") or "no text kept" in changes.lower():
            continue
        cells.append(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell.get("licence", "")))
    return cells


def skill_licence_findings(skill_dir: Path) -> list[str]:
    """What is missing from a skill's licence record: references/sources.md, and a `license` that
    names MIT for the code and every data licence in the Licence column of sources.md."""
    findings: list[str] = []
    sources = skill_dir / "references" / "sources.md"
    listed = sources.read_text(encoding="utf-8") if sources.is_file() else ""
    if not listed:
        findings.append(
            "references/sources.md is missing: list each data file with its source, licence, date, "
            "sha256 and changes"
        )
    md = skill_dir / "SKILL.md"
    data, _ = skill_rules.parse_front_matter(md.read_text(encoding="utf-8")) if md.is_file() else (None, "")
    licence = data.get("license") if isinstance(data, dict) else None
    if not isinstance(licence, str) or not licence.strip():
        findings.append('SKILL.md has no license: say "MIT" for the code and name each data licence')
        return findings
    if "MIT" not in licence:
        findings.append(f"license {licence!r} does not name MIT, the licence of the code")
    missing = [
        name
        for name, pattern in DATA_LICENCES.items()
        if any(pattern.match(cell) for cell in licence_cells(listed)) and not pattern.search(licence)
    ]
    if missing:
        findings.append(
            f"license {licence!r} does not name {', '.join(missing)}, which references/sources.md "
            "lists: for example \"MIT; data CC BY 4.0, see references/sources.md\""
        )
    return findings


def lint_source_skills() -> None:
    """Every skill in m365/skills/, from source: the SKILL.md rules, file placement and licences."""
    if not SKILLS.is_dir():
        return
    for skill_dir in sorted(p for p in SKILLS.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        where = f"m365/skills/{skill_dir.name}"
        skill_errors, skill_warnings = skill_rules.check_skill(skill_dir)
        for message in skill_errors:
            error(where, message)
        for message in skill_warnings:
            warn(where, message)
        for message in skill_licence_findings(skill_dir):
            (error if SKILL_LICENCE_ERRORS else warn)(where, message)


def lint_readme(agent_id: str) -> None:
    folder = common.m365_agent_dir(agent_id)
    where = folder.relative_to(ROOT).as_posix()
    readme = folder / "README.md"
    if not readme.is_file():
        error(where, "README.md is missing")
        return
    if "licence tier" not in readme.read_text(encoding="utf-8").lower():
        warn(f"{where}/README.md", "does not state the licence tier")


def default_tokens() -> dict:
    try:
        return common.load_profile(DEFAULT_PROFILE)["tokens"]
    except common.ProfileError:
        return {}


def lint_brand_leakage(path: Path, profile: dict, defaults: dict) -> None:
    """Report default-profile branding that survived into a rebranded render.

    Only tokens whose value this profile changed: a profile that keeps the default brand on purpose
    (the integration example) is not leaking it. Dependency names are taken out first.
    """
    text = DEPENDENCY_NAMES.sub(" ", path.read_text(encoding="utf-8")).lower()
    for key, value in defaults.items():
        value = str(value)
        if not value or str(profile["tokens"].get(key, "")) == value:
            continue
        # Case-insensitive: the infix appears lower case inside generated resource names.
        if value.lower() in text:
            warn(
                rel(path),
                f"profile {profile['id']!r} still contains the default profile's {key} value {value!r}. "
                "If that is not deliberate, check for a hard-coded value where a token belongs.",
            )


def lint_m365(profile: dict, targets: list[Path]) -> int:
    root = common.output_dir(profile["id"], M365_PLATFORM)
    if not targets:
        if not root.is_dir():
            print(f"nothing to lint at {rel(root)}, run `just render {profile['id']}` first", file=sys.stderr)
            return 2
        targets = sorted(
            agent
            for edition in common.EDITIONS
            if (root / edition).is_dir()
            for agent in (root / edition).iterdir()
            if agent.is_dir() and (agent / "declarativeAgent.json").is_file()
        )
    if not targets:
        print("nothing to lint, run `just render` first", file=sys.stderr)
        return 2

    lint_source_skills()
    defaults = default_tokens() if profile["id"] != DEFAULT_PROFILE else {}
    for target in targets:
        if not target.is_dir():
            print(f"not a directory: {target}", file=sys.stderr)
            return 2
        da, app = target / "declarativeAgent.json", target / "manifest.json"
        if not da.is_file():
            error(rel(target), "declarativeAgent.json is missing")
            continue
        lint_declarative_agent(da, profile)
        if app.is_file():
            lint_app_manifest(app)
        else:
            error(rel(target), "manifest.json is missing")
        if target.name in common.m365_agents():
            lint_readme(target.name)
        if defaults:
            lint_brand_leakage(da, profile, defaults)
            for skill_md in sorted(target.glob("skills/*/SKILL.md")):
                lint_brand_leakage(skill_md, profile, defaults)
    print(f"Linted {len(targets)} Microsoft 365 agent(s) in {rel(root)}/")
    return 0


def lint_security_copilot(profile: dict) -> None:
    sca = common.load_sca()
    if sca is None:
        print(common.SCA_MISSING)
        return
    rendered = common.output_dir(profile["id"], SC_PLATFORM)
    try:
        sc_errors, sc_warnings = sca.lint(profile, ROOT, rendered)
    except getattr(sca, "ScaError", ValueError) as exc:
        error("security-copilot", str(exc))
        return
    errors.extend(f"security-copilot: {m}" for m in sc_errors)
    warnings.extend(f"security-copilot: {m}" for m in sc_warnings)
    print(f"Linted Security Copilot agents in {rel(rendered)}/")


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint a rendered tree.")
    parser.add_argument("targets", nargs="*", help="rendered Microsoft 365 agent directories (default: all)")
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument("--platform", choices=("all", *common.PLATFORMS), default="all")
    args = parser.parse_args()

    try:
        profile = common.load_profile(args.profile)
    except common.ProfileError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2

    platforms = common.PLATFORMS if args.platform == "all" and not args.targets else (args.platform,)
    if args.targets:
        platforms = (M365_PLATFORM,)
    if M365_PLATFORM in platforms:
        status = lint_m365(profile, [Path(t).resolve() for t in args.targets])
        if status:
            return status
    if SC_PLATFORM in platforms:
        lint_security_copilot(profile)

    for message in infos:
        print(f"INFO  {message}")
    for message in warnings:
        print(f"WARN  {message}")
    for message in errors:
        print(f"ERROR {message}", file=sys.stderr)
    if errors:
        print(f"\n{len(errors)} error(s), {len(warnings)} warning(s).", file=sys.stderr)
        return 1
    print(f"\nClean, {len(warnings)} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
