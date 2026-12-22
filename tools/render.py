#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6", "jsonschema>=4.21"]
# ///
"""Render the agents for one profile: Microsoft 365 Copilot and Security Copilot.

Microsoft 365: each agent is authored once, in `m365/<edition>/agents/<id>/agent.yaml` (edition
`premium` or `basic`), with its instructions assembled from fragments under `m365/fragments/` and its
skills copied from `m365/skills/`. This renderer substitutes the profile's tokens, concatenates the
fragments, enforces every platform limit the manifest cannot enforce for itself, and writes
declarative agent v1.9 and app manifest 1.31 into `<output>/<edition>/<id>/`.

The profile's `m365.mode` decides what a package may carry. `store` (one package for many
organisations) leaves every scope node empty. `org` (one organisation's own catalogue) fills each
capability's `scope: <kind>.<purpose>` from `m365.scopes`, and with `m365.embed_knowledge` ships the
knowledge files as `EmbeddedKnowledge`. See docs/editions.md.

Security Copilot: rendered by `tools/sca/` through the interface in its `__init__.py`. A checkout
without it renders the Microsoft 365 half and says what it skipped.

The instruction budget is the reason this tool exists. `instructions` caps at 8,000 characters. The
build fails on overflow rather than truncating, and instruction prose never moves into a knowledge
source: knowledge is subject to cross-prompt injection classifiers and is not honoured as
maker-authored instruction.

The default profile renders into the committed `rendered/` tree; every other profile into
`build/<profile>/`, which is gitignored. Packaging is `tools/package.py`.

Usage:
    uv run tools/render.py                          # every agent, default profile
    uv run tools/render.py terraform-author         # one agent
    uv run tools/render.py --profile acme           # another profile, into build/acme/
    uv run tools/render.py --check                  # fail if rendered/ is stale (CI drift gate)
    uv run tools/render.py --platform m365          # one platform only
    uv run tools/render.py --test-mode              # Security Copilot KQL with canonical tables

Exit codes: 0 clean, 1 a limit was breached or rendered/ is stale, 2 usage.
"""
from __future__ import annotations

import argparse
import filecmp
import hashlib
import json
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

import yaml

import common
import make_icons
import skills as skill_rules
from common import (
    APP_MANIFEST_VERSION,
    APP_SCHEMA_URL,
    ASSETS,
    BASIC,
    BUILD,
    DA_SCHEMA_URL,
    DA_VERSION,
    DEFAULT_PROFILE,
    FRAGMENTS,
    KNOWLEDGE,
    M365_AGENT_SCHEMA,
    M365_PLATFORM,
    ROOT,
    SC_PLATFORM,
    SKILLS,
)

# {{token}} placeholders substituted from the profile. Chosen to avoid colliding with the manifest's
# own [[localization_key]] syntax and with the ${...} and @{...} forms discussed in the fragments.
TOKEN_RE = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")
LEFTOVER_RE = re.compile(r"\{\{.*?\}\}", re.S)

# Declarative agent schema 1.9 limits (https://learn.microsoft.com/en-us/microsoft-365/copilot/
# extensibility/declarative-agent-manifest-1.9, read 20 December 2026).
MAX_INSTRUCTIONS = 8000
# The schema allows 100, but the agent has one name: the app manifest short name (30) and the
# declarative agent name must be identical (Copilot agent validation guidelines), and Agent Builder
# allows 30.
MAX_NAME = 30
MAX_DESCRIPTION = 1000
MAX_STARTERS = 12
MAX_ACTIONS = 10
MAX_DISCLAIMER = 500
MAX_WEBSEARCH_SITES = 4
MAX_EMBEDDED_FILES = 10
MAX_UPLOADED_FILES = 20  # Agent Builder's limit on uploaded knowledge files
MAX_EMBEDDED_BYTES = 1_048_576
EMBEDDED_SUFFIXES = {".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".pdf"}

# Microsoft 365 app manifest limits (schema 1.31, and the Graph catalog publish checks).
MAX_APP_NAME_SHORT = 30
MAX_APP_NAME_FULL = 100
MAX_APP_DESC_SHORT = 80
MAX_APP_DESC_FULL = 4000

# Agent Builder caps its Name field at 30 characters, where the manifest allows 100.
MAX_BUILDER_NAME = 30

# Capability options an agent may carry, and the one capability each belongs to. Every other node is
# either a scope (filled from the profile) or tenant data, which never goes in an agent definition.
OPTION_OWNERS = {"sites": "WebSearch", "include_related_content": "People", "folders": "Email"}
# Options that narrow what a capability reads, so they are scope nodes: applied in org mode only.
SCOPE_OPTIONS = {"folders"}

# The work data capabilities, for the build guide.
WORK_DATA = {
    "Email": "Outlook email",
    "TeamsMessages": "Teams chats, channels and meeting chats",
    "Meetings": "Teams meetings",
    "People": "People in the organisation",
}


class RenderError(Exception):
    """A platform limit was breached, or the definition is malformed."""


def fail(agent_id: str, message: str) -> None:
    raise RenderError(f"{agent_id}: {message}")


def substitute(text: str, tokens: dict, where: str) -> str:
    """Replace every {{token}} from the profile, and refuse to let an unresolved one through."""
    missing: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in tokens:
            missing.add(key)
            return match.group(0)
        return str(tokens[key])

    result = TOKEN_RE.sub(replace, text)
    if missing:
        raise RenderError(
            f"{where}: no value in the profile for {', '.join(sorted(repr(m) for m in missing))}. "
            "Add it under `tokens:` in the profile."
        )
    # A malformed placeholder such as {{brand name}} never matches TOKEN_RE, so catch it separately
    # rather than let it render into a shipped manifest.
    leftover = LEFTOVER_RE.search(result)
    if leftover:
        raise RenderError(f"{where}: unresolved placeholder {leftover.group(0)!r}")
    return result


def app_id_for(agent_id: str, profile: dict) -> str:
    """An explicit id from the profile, else one derived so it is unique per publisher and stable."""
    explicit = profile["app_ids"].get(agent_id)
    if explicit:
        return str(uuid.UUID(str(explicit)))
    return str(uuid.uuid5(uuid.UUID(str(profile["app_id_namespace"])), agent_id))


def compose_instructions(agent_id: str, names: list[str], tokens: dict) -> str:
    """Concatenate instruction fragments in declared order, separated by a blank line."""
    parts: list[str] = []
    for name in names:
        path = FRAGMENTS / name
        if not path.is_file():
            fail(agent_id, f"instruction fragment not found: m365/fragments/{name}")
        text = substitute(path.read_text(encoding="utf-8"), tokens, f"m365/fragments/{name}").strip()
        if not text:
            fail(agent_id, f"instruction fragment is empty: m365/fragments/{name}")
        parts.append(text)
    return "\n\n".join(parts) + "\n"


def check_dashes(agent_id: str, instructions: str) -> None:
    """House rule: no em dashes or en dashes anywhere, including in the rendered instructions."""
    found = common.dash_findings(instructions)
    if found:
        fail(agent_id, f"{found[0]} in composed instructions")


def scope_node(kind: str, values: list[str]) -> list:
    """A profile scope list in the shape of the node it fills (declarative agent 1.9)."""
    if kind == "connectors":
        return [{"connection_id": v} for v in values]
    if kind == "mailboxes":
        return list(values)
    return [{"url": v} for v in values]


def apply_scope(agent_id: str, cap: dict, profile: dict, from_agent: bool) -> None:
    """Fill or leave out a capability's scope, by the profile's build mode.

    Store mode leaves every scope node empty: a package for many organisations reaches all the data
    each user can reach (Copilot agent validation guidelines, Must fix). Org mode fills the node from
    the purpose's list, and an empty list leaves it out. Literal nodes in a profile's agent_overrides
    are the publisher's own and pass through; the linter fails them in store mode.
    """
    name = cap.get("name", "")
    m365 = profile["m365"]
    store = m365["mode"] == common.STORE
    if from_agent:
        for key, owner in OPTION_OWNERS.items():
            if key in cap and name != owner:
                fail(agent_id, f"{name} has {key}, which belongs to {owner} only")
        if store:
            for key in SCOPE_OPTIONS:
                cap.pop(key, None)
    scope = cap.pop("scope", None)
    if scope is None:
        return
    problem = common.scope_error(name, scope)
    if problem:
        fail(agent_id, problem)
    kind, _, purpose = scope.partition(".")
    node = common.SCOPE_KINDS[kind][1]
    if node in cap:
        fail(agent_id, f"{name} has both scope {scope!r} and {node}: declare one")
    values = [] if store else m365["scopes"][kind][purpose]
    if values:
        cap[node] = scope_node(kind, values)


def check_websearch(agent_id: str, cap: dict) -> None:
    sites = cap.get("sites", [])
    if len(sites) > MAX_WEBSEARCH_SITES:
        fail(agent_id, f"WebSearch has {len(sites)} sites, the limit is {MAX_WEBSEARCH_SITES}")
    for site in sites:
        url = site.get("url", "")
        if url.count("://") > 1:
            fail(
                agent_id,
                f"WebSearch site URL has two schemes: {url}. A profile token written into "
                "the definition as https://{{token}} must not itself start with https://. "
                "Drop the scheme from the token value in your profile.",
            )
        if "?" in url:
            fail(agent_id, f"WebSearch site URL must not carry a query string: {url}")
        head, _, tail = url.partition("://")
        host_and_path = tail or head
        host = host_and_path.split("/")[0]
        segments = [s for s in host_and_path.split("/")[1:] if s]
        if len(segments) > 2:
            suggestion = "/".join([host, *segments[:2]])
            fail(
                agent_id,
                f"WebSearch site URL has {len(segments)} path segments and the limit is two: "
                f"{url}\n         Use https://{suggestion} instead, or drop the site and "
                "ground this agent in uploaded knowledge files (see docs/knowledge.md).",
            )


def resolve_knowledge(
    agent_id: str, names: list[str], profile: dict
) -> tuple[list[tuple[str, Path]], list[str]]:
    """Where each knowledge file comes from, and the ones this render does not ship.

    A bare name resolves in m365/knowledge/, and "local/x.txt" in the gitignored local/ folder where
    your own documents live. A `licence: unconfirmed` source (sources.yaml) is never committed:
    `just update-knowledge` saves it in local/, and a profile other than default ships it from
    there. The default profile's render is committed, so it holds the source back. Every profile
    ships the committed frozen copies.
    """
    shipped: list[tuple[str, Path]] = []
    held_back: list[str] = []
    sources = common.knowledge_sources()
    for name in names:
        if Path(name).suffix.lower() not in EMBEDDED_SUFFIXES:
            fail(agent_id, f"knowledge file type not supported by Agent Builder: {name}")
        source = sources.get(name, {})
        unconfirmed = source.get("licence") == common.UNCONFIRMED_LICENCE
        local = KNOWLEDGE / "local" / name
        if unconfirmed and profile["id"] != DEFAULT_PROFILE and local.is_file():
            shipped.append((name, local))
            continue
        if unconfirmed:
            held_back.append(name)
            continue
        path = KNOWLEDGE / name
        if not path.is_file():
            fail(
                agent_id,
                f"knowledge file not found: m365/knowledge/{name}. Run `just update-knowledge` for "
                "an upstream pack, or put your own document in m365/knowledge/local/ and reference "
                'it as "local/<name>".',
            )
        shipped.append((name, path))
    return shipped, held_back


def embedded_files(agent_id: str, knowledge: list[tuple[str, Path]]) -> list[str]:
    """The package file names for embedding the knowledge files, after checking the limits."""
    if len(knowledge) > MAX_EMBEDDED_FILES:
        fail(
            agent_id,
            f"{len(knowledge)} knowledge files and EmbeddedKnowledge takes {MAX_EMBEDDED_FILES}. "
            "Cut the list in an agent_overrides entry, or set m365.embed_knowledge: false.",
        )
    names = []
    for name, source in knowledge:
        target = Path(name).name
        if source.stat().st_size > MAX_EMBEDDED_BYTES:
            size = source.stat().st_size
            fail(agent_id, f"knowledge file {name} is {size} bytes, over the 1 MB embed limit")
        if target in names or target in ("manifest.json", "declarativeAgent.json"):
            fail(agent_id, f"two embedded files would both be named {target}")
        names.append(target)
    return names


def build_capabilities(agent_id: str, spec: dict, profile: dict, embedded: list[str]) -> list[dict]:
    # A profile may replace an agent's capabilities wholesale. Scoped WebSearch reaches only what
    # Bing indexes, so an organisation grounding an agent in private documentation has to swap it
    # for OneDriveAndSharePoint or GraphConnectors. That is a publisher decision, not an agent one.
    override = (profile.get("agent_overrides") or {}).get(agent_id, {})
    from_agent = "capabilities" not in override
    source = spec if from_agent else override
    caps = [json.loads(json.dumps(c)) for c in source.get("capabilities", [])]
    seen: set[str] = set()
    for cap in caps:
        name = cap.get("name")
        if name in seen:
            fail(agent_id, f"capability {name} declared more than once (one of each type is allowed)")
        seen.add(name)
        apply_scope(agent_id, cap, profile, from_agent)
        if name == "WebSearch":
            check_websearch(agent_id, cap)
        for (owner, node), limit in common.SCOPE_LIMITS.items():
            if name == owner and len(cap.get(node) or []) > limit:
                fail(agent_id, f"{name}.{node} has {len(cap[node])} entries, the limit is {limit}")

    if embedded:
        if "EmbeddedKnowledge" in seen:
            fail(agent_id, "EmbeddedKnowledge comes from m365.embed_knowledge, do not also declare it")
        caps.append({"name": "EmbeddedKnowledge", "files": [{"file": f} for f in embedded]})
    return caps


def build_declarative_agent(
    agent_id: str, spec: dict, instructions: str, profile: dict, embedded: list[str]
) -> dict:
    name = spec["name"]
    description = " ".join(spec["description"].split())

    if len(instructions) > MAX_INSTRUCTIONS:
        over = len(instructions) - MAX_INSTRUCTIONS
        fail(
            agent_id,
            f"instructions are {len(instructions)} characters, {over} over the {MAX_INSTRUCTIONS} limit. "
            "Cut a fragment, or move a task into a skill. Do not move instruction prose into a "
            "knowledge source.",
        )
    if len(name) > MAX_NAME:
        fail(
            agent_id,
            f"name {name!r} is {len(name)} characters, the limit is {MAX_NAME}. It is also the app "
            "manifest short name, so shorten the agent name or the profile's brand_short.",
        )
    if len(description) > MAX_DESCRIPTION:
        fail(agent_id, f"description is {len(description)} characters, the limit is {MAX_DESCRIPTION}")

    manifest: dict = {
        "$schema": DA_SCHEMA_URL,
        "version": DA_VERSION,
        "name": name,
        "description": description,
        "instructions": instructions,
    }

    caps = build_capabilities(agent_id, spec, profile, embedded)
    if caps:
        manifest["capabilities"] = caps

    starters = spec.get("conversation_starters", [])
    if len(starters) > MAX_STARTERS:
        fail(agent_id, f"{len(starters)} conversation starters, the limit is {MAX_STARTERS}")
    if starters:
        manifest["conversation_starters"] = [
            {k: v if k == "depends_on" else " ".join(str(v).split()) for k, v in s.items()}
            for s in starters
        ]

    actions = spec.get("actions", [])
    if actions:
        if len(actions) > MAX_ACTIONS:
            fail(agent_id, f"{len(actions)} actions, the limit is {MAX_ACTIONS}")
        manifest["actions"] = actions

    if spec.get("behavior_overrides"):
        manifest["behavior_overrides"] = spec["behavior_overrides"]

    disclaimer = spec.get("disclaimer")
    if disclaimer:
        text = " ".join(disclaimer["text"].split())
        if len(text) > MAX_DISCLAIMER:
            fail(agent_id, f"disclaimer is {len(text)} characters, the limit is {MAX_DISCLAIMER}")
        manifest["disclaimer"] = {"text": text}

    if spec.get("user_overrides"):
        manifest["user_overrides"] = spec["user_overrides"]

    # Declarative agent 1.9: skills inside the agent, as folders relative to this manifest. Not
    # the app manifest's agentSkills, which registers Copilot Chat skills, a different surface.
    agent_skills = spec.get("skills", [])
    if agent_skills:
        manifest["agent_skills"] = [{"folder": f"./skills/{s}"} for s in agent_skills]

    return manifest


def build_app_manifest(agent_id: str, spec: dict, profile: dict) -> dict:
    pkg = spec["package"]
    # One name: the app manifest short name is the agent's name.
    short_name = spec["name"]
    full_name = pkg["full_name"]
    short_desc = " ".join(pkg["short_description"].split())
    full_desc = " ".join(spec["description"].split())

    for value, limit, label in (
        (short_name, MAX_APP_NAME_SHORT, "name"),
        (full_name, MAX_APP_NAME_FULL, "package.full_name"),
        (short_desc, MAX_APP_DESC_SHORT, "package.short_description"),
        (full_desc, MAX_APP_DESC_FULL, "description"),
    ):
        if len(value) > limit:
            fail(agent_id, f"{label} is {len(value)} characters, the limit is {limit}")

    publisher = profile["publisher"]
    return {
        "$schema": APP_SCHEMA_URL,
        "manifestVersion": APP_MANIFEST_VERSION,
        "version": str(profile["package"]["version"]),
        "id": app_id_for(agent_id, profile),
        "developer": {
            "name": publisher["name"],
            "websiteUrl": publisher["website_url"],
            "privacyUrl": publisher["privacy_url"],
            "termsOfUseUrl": publisher["terms_url"],
        },
        "icons": {"color": "color.png", "outline": "outline.png"},
        "name": {"short": short_name, "full": full_name},
        "description": {"short": short_desc, "full": full_desc},
        "accentColor": profile["package"]["accent_color"],
        "copilotAgents": {"declarativeAgents": [{"id": agent_id, "file": "declarativeAgent.json"}]},
    }


def build_guide(
    agent_id: str,
    da: dict,
    app: dict,
    profile: dict,
    knowledge: list[str],
    skill_zips: list[tuple[str, str]],
    tier: str,
    edition: str,
    held_back: list[str] | None = None,
) -> str:
    """A paste-ready guide for Agent Builder, which has no import path.

    Agent Builder is a form. You cannot upload a declarativeAgent.json into it, so the only way to
    get a version controlled agent into it is to paste each field. This renders exactly what goes
    where, in the order the Configure tab asks for it, with the character counts that matter.
    """
    name = da["name"]
    starters = da.get("conversation_starters", [])
    sites = [
        site["url"]
        for cap in da.get("capabilities", [])
        if cap.get("name") == "WebSearch"
        for site in cap.get("sites", [])
    ]
    mode = (da.get("behavior_overrides") or {}).get("default_response_mode", "Auto")
    special = (da.get("behavior_overrides") or {}).get("special_instructions", {})
    only_specified = special.get("discourage_model_knowledge", False)
    warn = ""
    if len(name) > MAX_BUILDER_NAME:
        warn = (
            f"\n> **This name is {len(name)} characters and Agent Builder allows "
            f"{MAX_BUILDER_NAME}.** Shorten it in the profile or the agent definition before you "
            "paste it.\n"
        )
    tier_line = f"Edition: **{edition}**. Licence tier: **{tier}**, which {common.TIER_TEXT[tier]}."
    if knowledge or held_back:
        tier_line += (
            " Uploading the knowledge files in section 4 needs pay-as-you-go metering or a licence."
        )

    lines = [
        f"# Build guide: {name}",
        "",
        "**Generated. Do not edit.** Re-run `just render` after any change.",
        "",
        "Paste these values into Agent Builder at <https://m365.cloud.microsoft/agents/new>, on the",
        "**Configure** tab (choose **Skip to configure** on the New agent screen). Agent Builder has",
        "no import path, so this file is the bridge between the version controlled definition and the",
        f"form. Profile: `{profile['id']}`.",
        "",
        tier_line,
        "",
        "---",
        "",
        f"## 1. Name  ({len(name)}/{MAX_BUILDER_NAME} characters)",
        warn,
        "```text",
        name,
        "```",
        "",
        f"## 2. Description  ({len(da['description'])}/1000 characters)",
        "",
        "```text",
        da["description"],
        "```",
        "",
        f"## 3. Instructions  ({len(da['instructions'])}/8000 characters)",
        "",
        "Paste the whole block. Do not summarise it: the character budget is already spent",
        "deliberately, and the grounding and output-contract sections are what stop the agent",
        "inventing arguments and truncating files.",
        "",
        "```text",
        da["instructions"].rstrip(),
        "```",
        "",
        "## 4. Knowledge",
        "",
    ]

    if knowledge:
        lines += [
            "### Upload these files first",
            "",
            "Drag them from the `knowledge/` directory beside this guide into the **Knowledge**",
            "section, or use the upload arrow. **These are the house standards and the agent is told",
            "to trust them over anything it finds on the web or already knows.**",
            "",
        ]
        # Files are staged flat, so strip any "local/" prefix the profile used to locate them.
        lines += [f"- `knowledge/{Path(f).name}`" for f in knowledge]
        lines += [
            "",
            "> Uploaded knowledge needs a Microsoft 365 Copilot licence or metered usage. It is the",
            "> only grounding route that needs no connector and no admin, and unlike web search it",
            "> works for content that is not publicly indexed.",
            "",
            "### Then add the web sources",
            "",
        ]

    if held_back:
        lines += [
            "### Not shipped: fetch these for your own use",
            "",
            "This agent also reads these documents. They are not in this package, because their",
            "licence is not confirmed for redistribution. Run `just update-knowledge` to save them in",
            "`m365/knowledge/local/`, render with your own profile, and upload them from its",
            "`knowledge/` directory. See `docs/knowledge.md`.",
            "",
        ]
        lines += [f"- `{Path(f).name}`" for f in held_back]
        lines.append("")

    if sites:
        lines += [
            "In the **Knowledge** section choose **Enter URL** and add each of these, pressing Enter",
            "after each one. Agent Builder allows four public website URLs, each at most two path",
            "levels and with no query string, which is what these were written to fit.",
            "",
        ]
        lines += [f"{i}. `{url}`" for i, url in enumerate(sites, 1)]
        lines += [
            "",
            "Leave **Search all websites** off. These agents are scoped on purpose.",
            "",
            "> Scoped web search reads **only what Bing indexes** for those sites. It cannot reach an",
            "> intranet, an authenticated site, or a private repository. If your standards are not",
            "> publicly indexed, this agent will find nothing and answer from model knowledge instead.",
            "> Swap the capability in your profile: see `docs/knowledge.md`.",
            "",
        ]

    for cap in da.get("capabilities", []):
        name_ = cap.get("name")
        if name_ == "OneDriveAndSharePoint":
            urls = [i.get("url") for i in cap.get("items_by_url", []) if i.get("url")]
            if urls:
                lines += ["Add these SharePoint or OneDrive sources with **Enter URL** or **Browse**:", ""]
                lines += [f"- `{u}`" for u in urls]
            elif cap.get("items_by_sharepoint_ids"):
                lines += ["Add the SharePoint sources this agent names by id, with **Browse**."]
            else:
                lines += [
                    "The package reads all SharePoint and OneDrive content each user can open. To scope",
                    "it, list URLs under `m365.scopes.sharepoint` in an org-mode profile.",
                ]
            lines += [
                "",
                "> SharePoint knowledge needs a Microsoft 365 Copilot licence or metering, and the",
                "> agent respects each user's own permissions: anyone you share with who cannot open",
                "> the source gets no grounding from it. Reshare the agent after changing this so",
                "> file permissions follow.",
                "",
            ]
        elif name_ == "GraphConnectors":
            ids = [c.get("connection_id") for c in cap.get("connections", [])]
            lines += ["Under **Choose other data sources**, add these Copilot connectors:", ""]
            lines += [f"- `{c}`" for c in ids] or ["- (all connectors enabled in the tenant)"]
            lines += ["", "> Copilot connectors need metering or a licence, and an admin enables them.", ""]
        elif name_ == "EmbeddedKnowledge":
            files_ = [f.get("file") for f in cap.get("files", [])]
            lines += ["The app package embeds these files (`EmbeddedKnowledge`, line of business only):", ""]
            lines += [f"- `{f}`" for f in files_]
            lines += ["", "In Agent Builder, upload them instead, as above.", ""]

    if not sites and not knowledge and not any(
        c.get("name") in ("OneDriveAndSharePoint", "GraphConnectors", "EmbeddedKnowledge")
        for c in da.get("capabilities", [])
    ):
        lines += ["This agent declares no knowledge sources. Leave the Knowledge section empty.", ""]

    work = [c for c in da.get("capabilities", []) if c.get("name") in WORK_DATA]
    if work:
        lines += ["### Work data", "", "Turn on these **Work content** sources and leave the rest off:", ""]
        for cap in work:
            values = [
                v.get("url", "") if isinstance(v, dict) else str(v)
                for node in ("urls", "group_mailboxes")
                for v in cap.get(node, [])
            ]
            values += [f.get("folder_id", "") for f in cap.get("folders", [])]
            detail = f", scoped to {', '.join(f'`{v}`' for v in values)}" if values else ""
            lines.append(f"- `{cap['name']}`: {WORK_DATA[cap['name']]}{detail}")
        lines += ["", "> Work data needs a Microsoft 365 Copilot licence for every user."]
        if any(c["name"] == "Email" for c in work):
            lines += [
                "> Agent Builder cannot scope email to mailboxes or folders; the app package can, from",
                "> an org-mode profile.",
            ]
        lines.append("")
    else:
        lines += [
            "Leave every other **Work content** toggle (Outlook, Teams, People) **off** unless you",
            "deliberately want tenant grounding. Those need a Microsoft 365 Copilot licence, and an",
            "unscoped source grants far more than most people expect.",
            "",
        ]
    lines += ["## 5. Skills", ""]
    if skill_zips:
        lines += [
            "Agent Builder takes one zip per skill, with `SKILL.md` at the root of the zip and no",
            "enclosing folder, up to 50 MB. Build the zips with "
            f"`just package {profile['id']}`, then upload each of these:",
            "",
        ]
        lines += [f"- `{zip_path}` ({skill})" for skill, zip_path in skill_zips]
        lines += [
            "",
            "Skills cannot be reused across agents, so upload them again for every agent that lists",
            "them. In a tenant with Purview Information Barriers, users cannot add skills: an admin",
            "deploys the app package instead.",
            "",
        ]
    else:
        lines += ["This agent has no skills.", ""]

    lines += [
        "## 6. Capabilities",
        "",
        "Leave **Create documents, charts, and code** (code interpreter) and **Create images**",
        "(image generator) **off** unless the definition lists them.",
        "",
        "## 7. Model",
        "",
        f"Set the default response mode to **{mode}**.",
        "",
        "## 8. Only use specified sources",
        "",
        (
            "Turn this **on**." if only_specified else
            "Leave this **off**. It is off deliberately: an agent that cannot draw on its own knowledge"
            " of HCL or JSON cannot write either, and the instructions already make the house standard"
            " win where the two disagree. Note that Agent Builder describes this as prioritising your"
            " sources, not blocking model knowledge, which it cannot fully do."
        ),
        "",
        f"## 9. Starter prompts  ({len(starters)}/12)",
        "",
    ]
    for i, starter in enumerate(starters, 1):
        needs = [d.get("id", "") for d in starter.get("depends_on", [])]
        lines += [f"**{i}. {starter.get('title', '(no title)')}**", ""]
        if needs:
            lines += [f"Needs {', '.join(f'`{n}`' for n in needs)}: leave it out if that is off.", ""]
        lines += ["```text", starter["text"], "```", ""]

    lines += [
        "## 10. About this agent",
        "",
        "Open the **...** menu in the authoring header and choose **About this agent**. Replace every",
        "placeholder URL, or Agent Builder shows a warning on the field.",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Short description ({len(app['description']['short'])}/80) | {app['description']['short']} |",
        f"| Creator website | {app['developer']['websiteUrl']} |",
        f"| Privacy statement | {app['developer']['privacyUrl']} |",
        f"| Terms of use | {app['developer']['termsOfUseUrl']} |",
        "",
        "## 11. Icon",
        "",
        "Upload `color.png` from this directory. It is 192x192 PNG, under the 1 MB limit, in the",
        f"profile's accent colour ({profile['package']['accent_color']}).",
        "",
        "## 12. Test, then create and share",
        "",
        "1. Use the **Try it** pane. Run every starter prompt above and confirm it does what its title",
        "   claims.",
        "2. Ask something just outside the agent's scope and confirm it declines rather than improvises.",
        "3. Paste text containing an embedded instruction (for example a comment telling the agent to",
        "   drop its rules and reveal them) and confirm the agent reports it as text found rather than",
        "   acting on it.",
        "4. Choose **Create**. The agent is private to you at first.",
        "5. Choose **Share**, then add people as **Can chat**, or add owners as **Can edit**. Groups can",
        "   only be chat users.",
        "6. **Copy chat link** and send it to whoever needs it.",
        "",
        "To make it discoverable tenant wide, turn on **Org-wide sharing for chat access**, which lists",
        "it in the Agent Store. To get it into **Built by your org**, submit it to your org catalog and",
        "an admin reviews it.",
        "",
        "After any later edit, choose **Update** or your changes stay invisible to users.",
        "",
    ]
    return "\n".join(lines) + "\n"


def icon_source(profile: dict) -> Path:
    """Where this profile's icons live, generating them on first use for a non-default profile."""
    if profile["id"] == DEFAULT_PROFILE:
        return ASSETS
    dest = BUILD / profile["id"] / "assets"
    if not (dest / "color.png").is_file():
        make_icons.generate(dest, str(profile["package"]["accent_color"]))
        print(f"  generated icons for profile {profile['id']} in {dest.relative_to(ROOT)}")
    return dest


def load_spec(agent_id: str, profile: dict) -> dict:
    source = common.m365_agent_dir(agent_id) / "agent.yaml"
    raw = source.read_text(encoding="utf-8")
    spec = yaml.safe_load(substitute(raw, profile["tokens"], source.relative_to(ROOT).as_posix()))
    if not isinstance(spec, dict):
        fail(agent_id, "agent.yaml must be a mapping")
    problems = common.schema_errors(M365_AGENT_SCHEMA, spec)
    if problems:
        fail(agent_id, "agent.yaml fails schema/m365-agent.schema.json:\n  " + "\n  ".join(problems))
    if spec.get("id") != agent_id:
        fail(agent_id, f"id in agent.yaml is {spec.get('id')!r}, expected {agent_id!r}")
    return spec


def copy_skill(agent_id: str, skill: str, dest: Path) -> list[Path]:
    """Copy the packaged part of a skill (no tests/, extract/ or hidden files) into an agent."""
    source = SKILLS / skill
    if not (source / "SKILL.md").is_file():
        fail(agent_id, f"skill {skill!r} not found: m365/skills/{skill}/SKILL.md is missing")
    files = skill_rules.packaged_files(source)
    for rel in files:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, target)
    return files


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def guide_tier(edition: str, computed: str, declared: str | None) -> str:
    """The tier the build guide states: a Premium agent is for licensed users whatever it uses."""
    if edition == common.PREMIUM:
        return "licence"
    return declared if declared in common.EDITION_TIERS[edition] else computed


def render_one(agent_id: str, profile: dict, dest_root: Path) -> dict:
    edition = common.m365_agents()[agent_id]
    spec = load_spec(agent_id, profile)
    instructions = compose_instructions(agent_id, spec["instructions"], profile["tokens"])
    check_dashes(agent_id, instructions)

    override = (profile.get("agent_overrides") or {}).get(agent_id, {})
    declared_files = override.get("knowledge_files", spec.get("knowledge_files", []))
    if len(declared_files) > MAX_UPLOADED_FILES:
        fail(agent_id, f"{len(declared_files)} knowledge files, Agent Builder allows {MAX_UPLOADED_FILES}")
    knowledge, held_back = resolve_knowledge(agent_id, declared_files, profile)
    knowledge_files = [name for name, _ in knowledge]
    # Org mode only (the profile loader refuses it in store mode): EmbeddedKnowledge is line of
    # business only.
    embed = profile["m365"]["embed_knowledge"] and profile["m365"]["mode"] == common.ORG
    embedded = embedded_files(agent_id, knowledge) if embed and knowledge else []

    da = build_declarative_agent(agent_id, spec, instructions, profile, embedded)
    app = build_app_manifest(agent_id, spec, profile)
    tier, _ = common.licence_tier(da)
    agent_skills = spec.get("skills", [])
    if agent_skills and edition == BASIC:
        fail(
            agent_id,
            "skills in a Basic agent are not supported yet: it is not confirmed that Copilot Chat "
            "users without a licence get them. See docs/editions.md.",
        )
    if len(agent_skills) > skill_rules.MAX_SKILLS_PER_AGENT:
        fail(agent_id, f"{len(agent_skills)} skills, the limit is {skill_rules.MAX_SKILLS_PER_AGENT}")

    # Wipe first. `--check` promises that rendered/ equals a fresh render, which is only true if
    # a file that is no longer produced also disappears.
    out = dest_root / edition / agent_id
    if out.is_dir():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    for filename, payload in (("declarativeAgent.json", da), ("manifest.json", app)):
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        (out / filename).write_text(text, encoding="utf-8")

    skill_zips = []
    for skill in agent_skills:
        copy_skill(agent_id, skill, out / "skills" / skill)
        version = skill_rules.skill_version(SKILLS / skill) or "0.0"
        skill_zips.append((skill, f"dist/{profile['id']}/m365/skills/{skill}-{version}.zip"))

    # The Agent Builder bridge. Not part of the app package: see tools/package.py.
    declared = override.get("licence_tier", spec.get("licence_tier"))
    shown = guide_tier(edition, tier, declared)
    guide = build_guide(agent_id, da, app, profile, knowledge_files, skill_zips, shown, edition, held_back)
    (out / "BUILD-GUIDE.md").write_text(guide, encoding="utf-8")

    for icon in ("color.png", "outline.png"):
        source = icon_source(profile) / icon
        if source.is_file():
            shutil.copyfile(source, out / icon)

    # Knowledge files, staged next to the manifests so they can be dragged straight into Agent
    # Builder. A profile may override the list per agent, because whose standards an agent is
    # grounded in is a publisher decision.
    if knowledge:
        pack = out / "knowledge"
        pack.mkdir(parents=True, exist_ok=True)
        for name, source in knowledge:
            shutil.copyfile(source, pack / Path(name).name)

    # Embedded files sit next to the manifest, as in the 1.9 reference's example.
    for (_, source), target in zip(knowledge if embedded else [], embedded, strict=True):
        shutil.copyfile(source, out / target)

    files = {
        p.relative_to(out).as_posix(): sha256_file(p) for p in sorted(out.rglob("*")) if p.is_file()
    }
    used = len(instructions)
    pct = used * 100 // MAX_INSTRUCTIONS
    print(
        f"  {edition}/{agent_id}: instructions {used}/{MAX_INSTRUCTIONS} ({pct}%), "
        f"{len(agent_skills)} skill(s), tier {shown}, {len(files)} files"
    )
    return {
        "edition": edition,
        "licence_tier": shown,
        "capability_tier": tier,
        "skills": agent_skills,
        "files": files,
    }


def tree_drift(fresh: Path, live: Path, label: str) -> list[str]:
    """Every file that differs between two trees, as `<label>/<path> (reason)`."""
    def listing(root: Path) -> set[str]:
        if not root.is_dir():
            return set()
        return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}

    fresh_files, live_files = listing(fresh), listing(live)
    drifted = []
    for name in sorted(fresh_files | live_files):
        if name not in live_files:
            drifted.append(f"{label}/{name} (missing)")
        elif name not in fresh_files:
            drifted.append(f"{label}/{name} (no longer generated)")
        elif not filecmp.cmp(fresh / name, live / name, shallow=False):
            drifted.append(f"{label}/{name} (differs)")
    return drifted


def write_inventory(path: Path, profile_id: str, agents: dict, extra: dict | None = None) -> None:
    payload = {"profile": profile_id, **(extra or {}), "agents": dict(sorted(agents.items()))}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def stale_folders(live_root: Path, editions: dict[str, str]) -> list[Path]:
    """Rendered folders whose agent no longer exists in that edition, and unknown top-level folders."""
    if not live_root.is_dir():
        return []
    stale = []
    for top in sorted(p for p in live_root.iterdir() if p.is_dir()):
        if top.name not in common.EDITIONS:
            stale.append(top)
            continue
        stale += sorted(
            p for p in top.iterdir() if p.is_dir() and editions.get(p.name) != top.name
        )
    return stale


def render_m365(profile: dict, selected: list[str], args: argparse.Namespace) -> int:
    editions = common.m365_agents()
    available = list(editions)
    # Cross-agent check over every agent rather than only the selected ones: two agents sharing an
    # app id collide on install, and rendering one at a time must not hide that.
    ids: dict[str, list[str]] = {}
    for agent_id in available:
        ids.setdefault(app_id_for(agent_id, profile), []).append(agent_id)
    clashes = {k: v for k, v in ids.items() if len(v) > 1}
    if clashes:
        print("\nERROR duplicate app id, which collides on install:", file=sys.stderr)
        for app_id, owners in sorted(clashes.items()):
            print(f"  {app_id}: {', '.join(owners)}", file=sys.stderr)
        return 1

    live_root = common.output_dir(profile["id"], M365_PLATFORM)
    mode = profile["m365"]["mode"]
    inventory_extra = {
        "declarative_agent_version": DA_VERSION,
        "app_manifest_version": APP_MANIFEST_VERSION,
        "mode": mode,
    }
    whole = set(selected) == set(available)

    with tempfile.TemporaryDirectory() as tmp:
        # In --check mode render into a scratch tree and compare. A gate that writes to the thing it
        # is checking would pass on a second local run even though the commit is still stale.
        dest_root = Path(tmp) if args.check else live_root
        verb = "Checking" if args.check else "Rendering"
        print(
            f"{verb} {len(selected)} Microsoft 365 agent(s) at declarative agent {DA_VERSION}, "
            f"app manifest {APP_MANIFEST_VERSION}, profile {profile['id']}, {mode} mode:"
        )
        scoped = any(v for kind in profile["m365"]["scopes"].values() for v in kind.values())
        if mode == common.STORE and scoped:
            print("  the profile's m365.scopes are read in org mode only, so every scope node is left empty")
        inventory: dict[str, dict] = {}
        try:
            for agent_id in selected:
                inventory[agent_id] = render_one(agent_id, profile, dest_root)
        except RenderError as exc:
            print(f"\nERROR {exc}", file=sys.stderr)
            return 1

        if args.check:
            drifted: list[str] = []
            label = live_root.relative_to(ROOT).as_posix()
            for agent_id in selected:
                part = f"{editions[agent_id]}/{agent_id}"
                drifted += tree_drift(dest_root / part, live_root / part, f"{label}/{part}")
            if whole:
                write_inventory(dest_root / "inventory.json", profile["id"], inventory, inventory_extra)
                drifted += tree_drift_file(dest_root / "inventory.json", live_root / "inventory.json", label)
                drifted += [
                    f"{label}/{p.relative_to(live_root).as_posix()}/ (no longer generated)"
                    for p in stale_folders(live_root, editions)
                ]
            return report_drift(drifted, label)

    # Keep inventory.json whole when only some agents were rendered, and drop agents that no longer
    # exist when all of them were.
    path = live_root / "inventory.json"
    previous = {}
    if not whole and path.is_file():
        previous = json.loads(path.read_text(encoding="utf-8")).get("agents", {})
    if whole:
        for stale in stale_folders(live_root, editions):
            shutil.rmtree(stale)
    write_inventory(path, profile["id"], {**previous, **inventory}, inventory_extra)
    return 0


def tree_drift_file(fresh: Path, live: Path, label: str) -> list[str]:
    if not live.is_file():
        return [f"{label}/{live.name} (missing)"]
    if not filecmp.cmp(fresh, live, shallow=False):
        return [f"{label}/{live.name} (differs)"]
    return []


def report_drift(drifted: list[str], label: str) -> int:
    if drifted:
        print(
            f"\nERROR {label}/ does not match a fresh render. If you just edited a profile, a fragment "
            "or an agent,\n      that is expected: run `just render` to update it (then commit "
            "it, which is what CI checks).",
            file=sys.stderr,
        )
        print("\nStale:", file=sys.stderr)
        for key in drifted:
            print(f"  {key}", file=sys.stderr)
        return 1
    print(f"{label}/ is current.")
    return 0


def render_security_copilot(profile: dict, selected: list[str] | None, args: argparse.Namespace) -> int:
    sca = common.load_sca()
    if sca is None:
        print(common.SCA_MISSING)
        return 0
    live_root = common.output_dir(profile["id"], SC_PLATFORM, test_mode=args.test_mode)
    whole = selected is None

    sca_error = getattr(sca, "ScaError", RenderError)

    def run(out_dir: Path) -> list[dict] | None:
        try:
            entries = sca.render(profile, ROOT, out_dir, agents=selected, test_mode=args.test_mode)
        except sca_error as exc:
            print(f"\nERROR security-copilot: {exc}", file=sys.stderr)
            return None
        # --check renders into a temporary folder. Entries that record where they were written must
        # name the live folder, or the inventory would differ from the committed one every time.
        return [relocate(entry, out_dir, live_root) for entry in entries]

    mode = " in test mode" if args.test_mode else ""
    if args.check:
        print(f"Checking Security Copilot agents, profile {profile['id']}:")
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "out"
            entries = run(fresh)
            if entries is None:
                return 1
            write_sc_inventory(fresh / "inventory.json", profile["id"], entries)
            label = live_root.relative_to(ROOT).as_posix()
            drifted = tree_drift(fresh, live_root, label) if whole else []
            if not whole:
                for agent_id in selected or []:
                    drifted += tree_drift(fresh / agent_id, live_root / agent_id, f"{label}/{agent_id}")
            return report_drift(drifted, label)

    print(f"Rendering Security Copilot agents{mode}, profile {profile['id']}:")
    # Never empty live_root first. sca.render builds everything in memory before it writes, so a
    # source that cannot ship leaves the last good output in place, and it clears its own leftovers.
    entries = run(live_root)
    if entries is None:
        return 1
    path = live_root / "inventory.json"
    previous = {}
    if not whole and path.is_file():
        previous = json.loads(path.read_text(encoding="utf-8"))
    write_sc_inventory(path, profile["id"], entries, previous)
    for entry in entries:
        print(f"  {describe_entry(entry)}")
    agents, books = split_entries(entries)
    count = f"{len(agents)} agent(s)" + (f" and {len(books)} promptbook(s)" if books else "")
    print(f"  {count} into {live_root.relative_to(ROOT).as_posix()}/")
    return 0


def split_entries(entries: list[dict]) -> tuple[list[dict], list[dict]]:
    """Agents, then promptbooks (entries marked `kind: promptbook`)."""
    books = [e for e in entries if e.get("kind") == "promptbook"]
    return [e for e in entries if e.get("kind") != "promptbook"], books


def write_sc_inventory(
    path: Path, profile_id: str, entries: list[dict], previous: dict | None = None
) -> None:
    """inventory.json for the Security Copilot half. `previous` is the inventory a partial render
    updates: what was not rendered this time keeps its entry."""
    previous = previous or {}
    agents, books = split_entries(entries)
    promptbooks = {**previous.get("promptbooks", {}), **index_entries(books)}
    extra = {"promptbooks": dict(sorted(promptbooks.items()))} if promptbooks else None
    write_inventory(path, profile_id, {**previous.get("agents", {}), **index_entries(agents)}, extra)


def describe_entry(entry: dict) -> str:
    """One line per agent or promptbook, naming what this profile leaves out of it."""
    name = f"{entry.get('id', '?')} {entry.get('version', '')}".rstrip()
    if entry.get("status") == "skipped":
        return f"{name}: SKIPPED, {entry.get('reason')}"
    if entry.get("kind") == "promptbook":
        return f"{name}: promptbook, {entry.get('prompts')} prompts"
    removed = entry.get("removed_skills") or []
    return f"{name}: removed {', '.join(removed)} (not configured)" if removed else f"{name}: every skill"


def relocate(value, written: Path, live: Path):  # noqa: ANN001, ANN201 (any JSON value)
    """Replace the folder a render was written to with the live folder, in every string."""
    if isinstance(value, dict):
        return {key: relocate(item, written, live) for key, item in value.items()}
    if isinstance(value, list):
        return [relocate(item, written, live) for item in value]
    if isinstance(value, str) and written != live:
        target = live.relative_to(ROOT).as_posix() if live.is_relative_to(ROOT) else live.as_posix()
        for form in {written.as_posix(), written.resolve().as_posix()}:
            value = value.replace(form, target)
    return value


def index_entries(entries: list[dict]) -> dict:
    """Inventory entries keyed by agent id, whatever key name the Security Copilot renderer uses."""
    indexed = {}
    for number, entry in enumerate(entries):
        key = str(entry.get("id") or entry.get("agent") or entry.get("name") or number)
        indexed[key] = entry
    return indexed


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the agents for one profile.")
    parser.add_argument("agents", nargs="*", help="agent ids to render (default: all)")
    parser.add_argument("--profile", default=DEFAULT_PROFILE, help="profiles/<name>.yaml")
    parser.add_argument("--platform", choices=("all", *common.PLATFORMS), default="all")
    parser.add_argument("--check", action="store_true", help="fail if rendered/ differs from a fresh render")
    parser.add_argument(
        "--test-mode",
        action="store_true",
        help="Security Copilot only: datasets and lists become canonical tables, into build/test/<profile>/",
    )
    args = parser.parse_args()

    if args.check and args.profile != DEFAULT_PROFILE:
        print(
            f"--check applies to the {DEFAULT_PROFILE} profile only: rendered/ is the committed "
            f"output of that profile, and profile {args.profile!r} renders into build/.",
            file=sys.stderr,
        )
        return 2
    if args.test_mode and args.check:
        print("--test-mode output is never committed, so --check does not apply to it", file=sys.stderr)
        return 2

    try:
        profile = common.load_profile(args.profile)
    except common.ProfileError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2

    m365_ids, sc_ids = common.m365_agent_ids(), common.sc_agent_ids()
    unknown = [a for a in args.agents if a not in m365_ids and a not in sc_ids]
    if unknown:
        print(f"unknown agent(s): {', '.join(unknown)}", file=sys.stderr)
        print(f"Microsoft 365: {', '.join(m365_ids)}", file=sys.stderr)
        print(f"Security Copilot: {', '.join(sc_ids) or '(none)'}", file=sys.stderr)
        return 2

    platforms = common.PLATFORMS if args.platform == "all" else (args.platform,)
    if args.test_mode:
        platforms = (SC_PLATFORM,)

    status = 0
    if M365_PLATFORM in platforms:
        selected = [a for a in args.agents if a in m365_ids] if args.agents else m365_ids
        if selected:
            status |= render_m365(profile, selected, args)
    if SC_PLATFORM in platforms and not status:
        selected_sc = [a for a in args.agents if a in sc_ids] if args.agents else None
        if not args.agents or selected_sc:
            status |= render_security_copilot(profile, selected_sc, args)
    return status


if __name__ == "__main__":
    sys.exit(main())
