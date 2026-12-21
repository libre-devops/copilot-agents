#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""Create a profile by asking, rather than by making you edit YAML.

Every prompt shows a default in brackets. Press Enter to take it. The point is that you can hold
Enter all the way through and still get a profile that renders, packages and passes the linter, then
fix the placeholders later when you know what they should be.

Placeholders are deliberately obvious (`https://example.invalid/...`) so that an unedited value is
visible in review rather than quietly shipping. `example.invalid` is reserved by RFC 2606 and can
never resolve, which is the point.

Usage:
    uv run tools/new_profile.py acme
    uv run tools/new_profile.py acme --defaults    # take every default, ask nothing
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "profiles"
KNOWLEDGE_LOCAL = ROOT / "m365" / "knowledge" / "local"
PROFILE_SCHEMA = ROOT / "schema" / "profile.schema.json"

# Agent Builder accepts these directly. Anything else text-like is converted to .txt, because
# Markdown, YAML and JSON are not accepted however sensible that would be.
UPLOADABLE = {".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".pdf"}
CONVERTIBLE = {".md", ".mdx", ".yaml", ".yml", ".json", ".hcl", ".tf", ".rst", ".adoc", ""}

# Which agents it is worth offering to reground in your own standards. The others are grounded in
# Microsoft's documentation or their skills, which are not yours to replace.
REGROUNDABLE = {
    "terraform-author": "Terraform standards",
    "logic-app-author": "Logic App standards",
}

BRAND_ACCENT = "#15803D"

# Agent names are "<brand_short> <noun>" and 30 characters at most (they are also the app manifest
# short name). The longest noun is 22 characters, which leaves 7 for the prefix and a space.
MAX_BRAND_SHORT = 7

# Hosts that almost always sit behind a login. Scoped web search reads only the Bing index, so a
# site like this returns nothing and the agent quietly falls back to its own knowledge instead.
PRIVATE_HINTS = (
    "atlassian.net", "sharepoint.com", "visualstudio.com", "dev.azure.com",
    "confluence", "intranet", ".internal", ".corp", ".local", "localhost",
)


def default_short(name: str) -> str:
    """The agent name prefix offered by default: the whole name in capitals when it fits, so acme2
    stays ACME2 and never collides with acme. A longer name keeps its first four characters and,
    when they fit, its trailing digits: northwind2 gives NORT2."""
    alnum = re.sub(r"[^A-Za-z0-9]", "", name).upper() or "ORG"
    if len(alnum) <= MAX_BRAND_SHORT:
        return alnum
    digits = re.search(r"[0-9]*$", alnum).group(0)
    head = alnum[:4]
    return head + digits if digits and len(head + digits) <= MAX_BRAND_SHORT else head


def normalise_url(raw: str) -> tuple[str, list[str]]:
    """Coerce a publisher URL into the HTTPS form the app manifest requires.

    The opposite of normalise_site, and the asymmetry is worth stating: publisher URLs are written
    into the manifest verbatim and must be absolute HTTPS, while docs_url is written into the agent
    definition as https://{{docs_url}} and so must not carry a scheme. Rather than expect anyone to
    remember which is which, both prompts accept either form and fix it here.
    """
    notes: list[str] = []
    value = raw.strip().rstrip("/")
    if value.startswith("http://"):
        value = "https://" + value[len("http://"):]
        notes.append("upgraded http:// to https://, which the app manifest requires")
    elif not value.startswith("https://"):
        value = "https://" + value
        notes.append("added https://, which the app manifest requires")
    return value, notes


def normalise_site(raw: str) -> tuple[str, list[str]]:
    """Coerce whatever the user pasted into something usable as a scoped web search site.

    The agent definitions write this token as `https://{{docs_url}}`, so the value must not carry a
    scheme of its own. Scoped web search also allows at most two path segments and no query string,
    and a URL breaking either rule fails the render rather than the prompt, which is far too late to
    be useful.
    """
    notes: list[str] = []
    value = raw.strip()

    stripped = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", value)
    if stripped != value:
        notes.append("removed the scheme, because the agent definition adds https:// itself")
        value = stripped

    trimmed = value.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    if trimmed != value:
        notes.append("removed the query string, which scoped web search rejects")
        value = trimmed

    host, _, path = value.partition("/")
    segments = [seg for seg in path.split("/") if seg]
    if len(segments) > 2:
        value = "/".join([host, *segments[:2]])
        notes.append(
            f"trimmed {len(segments)} path segments to two, which is the scoped web search limit"
        )

    if any(hint in host.lower() for hint in PRIVATE_HINTS):
        notes.append(
            f"{host} looks like it needs a login. Scoped web search reads only the Bing index, so "
            "it will return nothing from there. Ground the agents in uploaded knowledge files "
            "instead: see docs/knowledge.md"
        )

    return value, notes


def ask(prompt: str, default: str, interactive: bool) -> str:
    if not interactive:
        return default
    try:
        answer = input(f"  {prompt}\n    [{default}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  cancelled")
        raise SystemExit(1) from None
    return answer or default


def import_knowledge(raw: str, profile: str, label: str) -> tuple[list[str], list[str]]:
    """Copy the user's documents into m365/knowledge/local/, converting where Agent Builder needs it.

    Accepts a single file or a directory. Names are prefixed with the profile so an imported
    document can never collide with an upstream pack, and everything lands in m365/knowledge/local/,
    which is gitignored: internal standards must not become committable by being put in the
    obvious place.
    """
    notes: list[str] = []
    source = Path(raw.strip()).expanduser()
    if not source.exists():
        return [], [f"{source} does not exist, keeping the default {label}"]

    candidates = sorted(p for p in source.iterdir() if p.is_file()) if source.is_dir() else [source]
    imported: list[str] = []
    KNOWLEDGE_LOCAL.mkdir(parents=True, exist_ok=True)

    for item in candidates:
        suffix = item.suffix.lower()
        target_name = f"{profile}-{slug(item.stem)}"
        if suffix in UPLOADABLE:
            target = KNOWLEDGE_LOCAL / f"{target_name}{suffix}"
            target.write_bytes(item.read_bytes())
        elif suffix in CONVERTIBLE:
            try:
                text = item.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                notes.append(f"skipped {item.name}: not readable as text")
                continue
            target = KNOWLEDGE_LOCAL / f"{target_name}.txt"
            target.write_text(f"# {item.name}\n\n{text}", encoding="utf-8")
            notes.append(f"converted {item.name} to {target.name}, Agent Builder does not accept {suffix}")
        else:
            notes.append(f"skipped {item.name}: Agent Builder does not accept {suffix}")
            continue
        imported.append(f"local/{target.name}")

    if not imported:
        notes.append(f"nothing usable found, keeping the default {label}")
    return imported, notes


def scope_lines() -> str:
    """Every scope purpose from the profile schema, each an empty list, as YAML under m365.scopes."""
    schema = json.loads(PROFILE_SCHEMA.read_text(encoding="utf-8"))
    kinds = schema["properties"]["m365"]["properties"]["scopes"]["properties"]
    lines = []
    for kind, body in kinds.items():
        lines.append(f"    {kind}:")
        lines += [f"      {purpose}: []" for purpose in body["properties"]]
    return "\n".join(lines)


def yaml_string(value: str) -> str:
    """A YAML scalar for a free-text value, quoted so a colon or a hash cannot change its meaning."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-") or "profile"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a profile interactively.")
    parser.add_argument("name", help="profile name, used as the file name and the id")
    parser.add_argument("--defaults", action="store_true", help="accept every default without asking")
    parser.add_argument(
        "--brief",
        action="store_true",
        help="suppress the closing next-steps block, for a caller that prints its own",
    )
    args = parser.parse_args()

    name = slug(args.name)
    target = PROFILES / f"{name}.yaml"
    if target.exists():
        print(f"{target.relative_to(ROOT)} already exists", file=sys.stderr)
        return 1

    interactive = not args.defaults and sys.stdin.isatty()
    if interactive:
        print(f"\nCreating profiles/{name}.yaml. Press Enter to accept each default.\n")

    org = ask("Organisation name, as it appears to users", args.name.title(), interactive)
    short = ask("Short prefix for agent names, up to 7 characters", default_short(name), interactive)
    if len(short) > MAX_BRAND_SHORT:
        print(f"    note: agent names are 30 characters at most, so the prefix is cut to {MAX_BRAND_SHORT}")
        short = short[:MAX_BRAND_SHORT].strip()
    infix = ask("Lower case product code used inside generated resource names", name[:3].lower(), interactive)

    # Derived rather than asked. Two more prompts for values that follow mechanically from the
    # organisation name would be friction for nothing, and both are overridable by editing the
    # profile afterwards.
    #   cmdlet_prefix  the noun prefix on every PowerShell helper, so the module cannot clash with
    #                  a built-in cmdlet: LDO -> Ldo, ACME -> Acme.
    #   ps_module_name the module those helpers live in: Libre DevOps -> LibreDevOpsHelpers.
    cmdlet_prefix = short.capitalize()
    ps_module_name = f"{''.join(ch for ch in org if ch.isalnum())}Helpers"

    domain = f"{name}.example.invalid"

    def ask_url(prompt: str, default: str) -> str:
        value, notes = normalise_url(ask(prompt, default, interactive))
        for note in notes:
            print(f"    note: {note}")
        return value

    website = ask_url("Website URL", f"https://{domain}")
    privacy = ask_url("Privacy statement URL", f"{website}/privacy")
    terms = ask_url("Terms of use URL", f"{website}/terms")
    docs_raw = ask(
        "Where your standards live (paste a URL, it gets normalised)",
        f"{domain}/standards",
        interactive,
    )
    docs, docs_notes = normalise_site(docs_raw)
    for note in docs_notes:
        print(f"    note: {note}")
    registry_raw = ask("Terraform registry namespace", "registry.terraform.io/namespaces", interactive)
    registry, registry_notes = normalise_site(registry_raw)
    for note in registry_notes:
        print(f"    note: {note}")
    # The namespace alone names module sources in instructions (<namespace>/<module>/azurerm), where
    # a host would read as a URL to store policy 1140.9.
    namespace_default = registry.rstrip("/").rsplit("/", 1)[-1] if "/namespaces/" in registry else name
    namespace_raw = ask(
        "Module source namespace, as in <namespace>/<module>/azurerm", namespace_default, interactive
    )
    registry_namespace = re.sub(r"[./:\s]+", "-", namespace_raw.strip()).strip("-") or name
    if registry_namespace != namespace_raw.strip():
        print(f"    note: the namespace takes no scheme, host, dot or slash, using {registry_namespace}")
    accent = ask("Accent colour for the icons, as #RRGGBB", BRAND_ACCENT, interactive)
    version = ask("App package version, must not start with 0", "1.0.0", interactive)
    mode = ask(
        "Microsoft 365 packages for org (your own catalogue) or store (many organisations)",
        "org",
        interactive,
    ).strip().lower()
    if mode not in ("org", "store"):
        print("    note: the build mode is org or store, using org")
        mode = "org"

    # Security Copilot. Names, publisher and cost controls; every schedule stays off by default.
    if interactive:
        print("\n  Security Copilot agents. Press Enter to keep each default.\n")
    prefix_default = re.sub(r"[^A-Za-z0-9]", "", org) or "Custom"
    prefix_raw = ask("Skillset name prefix (letters and digits only)", prefix_default, interactive)
    prefix = re.sub(r"[^A-Za-z0-9]", "", prefix_raw) or "Custom"
    if prefix != prefix_raw:
        print(f"    note: removed characters Security Copilot does not allow in a skillset name: {prefix}")
    sc_publisher = ask("Publisher shown on the agents (not 'Custom')", org, interactive)
    if sc_publisher.strip().lower() == "custom":
        sc_publisher = org
        print("    note: Security Store review rejects the publisher 'Custom', using the organisation name")
    product = ask("Product name shown on the agents", "Copilot Agents", interactive)
    max_items = ask("Items each fetch returns per run (the main SCU cost control)", "5", interactive)
    if not max_items.isdigit() or int(max_items) < 1:
        print("    note: max_items must be a whole number of at least 1, using 5")
        max_items = "5"
    backend_raw = ask("Preferred data, in order (defender, sentinel)", "defender, sentinel", interactive)
    choices = [b.strip().lower() for b in backend_raw.split(",")]
    backend = [b for b in choices if b in ("defender", "sentinel")]
    backend = list(dict.fromkeys(backend)) or ["defender", "sentinel"]
    ledger = ask(
        "Ticket ledger: a table or KQL query giving the ticket per incident (Enter to leave it off)",
        "",
        interactive,
    ).strip()

    # Microsoft Perception and Defender cases. The agents skip what Perception's Triage Agent
    # already handled, so they need to know how to recognise it.
    if interactive:
        print("\n  Microsoft Perception and Defender cases. Press Enter to keep each default.\n")
    agent_tag = ask("Incident tag the Perception Triage Agent adds", "Agent", interactive).strip() or "Agent"
    owners_raw = ask(
        "Perception agent identities, as shown in incident Owner (comma separated, Enter for none)",
        "",
        interactive,
    )
    owners = list(dict.fromkeys(o.strip() for o in owners_raw.split(",") if o.strip()))
    age = ask("Minutes an alert must age before the agents triage it", "15", interactive).strip()
    if not age.isdigit():
        print("    note: the alert age must be a whole number of minutes, using 15")
        age = "15"
    titles_raw = ask(
        "Alert titles the Triage Agent covers (comma separated, Enter for none)", "", interactive
    )
    titles = list(dict.fromkeys(x.strip() for x in titles_raw.split(",") if x.strip()))
    cases_on = ask("Read Defender cases from SecurityCaseEvent (needs a workspace)", "no", interactive)
    cases_entry = "{adapter: sentinel}" if cases_on.strip().lower() in ("y", "yes") else "null"

    # Knowledge. The agents ship the Libre DevOps standards; this is where you swap in your own.
    overrides: dict[str, list[str]] = {}
    if interactive:
        print("\n  Knowledge. The agents ship the Libre DevOps standards as uploaded files.")
        print("  Give a path to a file or a folder to use your own, or press Enter to keep them.")
        print("  Anything you import goes in m365/knowledge/local/, which is gitignored.\n")
    for agent_id, label in REGROUNDABLE.items():
        answer = ask(f"Your {label} (file or folder, Enter to keep the default)", "", interactive)
        if not answer.strip():
            continue
        imported, notes = import_knowledge(answer, name, label)
        for note in notes:
            print(f"    note: {note}")
        if imported:
            overrides[agent_id] = imported
            print(f"    imported {len(imported)} file(s) for {agent_id}")

    namespace = uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}.copilot-agents")
    if ledger:
        query = ledger.replace("\n", "\n      ")
        ledger_block = f"  ticket_ledger:\n    target: Sentinel\n    query: |\n      {query}\n"
    else:
        ledger_block = "  ticket_ledger: null\n"

    if overrides:
        block = (
            "\n# Your own knowledge, imported into m365/knowledge/local/ which is gitignored.\n"
            "agent_overrides:\n"
        )
        for agent_id, files_ in overrides.items():
            block += f"  {agent_id}:\n    knowledge_files:\n"
            block += "".join(f"      - {f}\n" for f in files_)
    else:
        block = """
# Ground the agents in your own documents instead of the Libre DevOps ones:
#
#   1. Put your standards in m365/knowledge/local/ (gitignored) as .txt, .pdf or .docx
#   2. Point the agents at them here, prefixing the name with local/
#
# agent_overrides:
#   terraform-author:
#     knowledge_files:
#       - local/our-terraform-standard.txt
#
# To ground an agent in SharePoint instead (org mode), override its capabilities with a scope and
# list the site under m365.scopes.sharepoint.engineering_standards:
#
#   terraform-author:
#     capabilities:
#       - name: OneDriveAndSharePoint
#         scope: sharepoint.engineering_standards
"""

    target.write_text(
        f"""# {org} profile, created by `just new-profile {name}`.
#
# Anything left as example.invalid is a placeholder: RFC 2606 reserves that suffix so it can never
# resolve, which makes an unedited value obvious rather than silently wrong. The app manifest
# requires these URLs to be HTTPS and to resolve, so replace them before publishing an app package.
# The Agent Builder path does not check them.
#
# This file is gitignored. See docs/profiles.md.
---
id: {name}

tokens:
  brand_short: {short}
  brand_name: {org}
  brand_infix: {infix}
  registry_url: {registry}
  registry_namespace: {registry_namespace}
  docs_url: {docs}
  cmdlet_prefix: {cmdlet_prefix}
  ps_module_name: {ps_module_name}

publisher:
  name: {org}
  website_url: {website}
  privacy_url: {privacy}
  terms_url: {terms}

package:
  version: {version}
  accent_color: "{accent}"

app_id_namespace: {namespace}
app_ids: {{}}

# Microsoft 365 build mode. org: your own catalogue (line of business), with each agent's work data
# scoped to the lists below. store: one package for many organisations, every scope left empty.
# An empty list leaves the node out, so the agent reads all of that data its user can reach.
# See docs/editions.md.
m365:
  mode: {mode}
  scopes:
{scope_lines()}
  embed_knowledge: false     # org mode only: knowledge files in the package as EmbeddedKnowledge

security_copilot:
  descriptor_prefix: {prefix}
  publisher: {yaml_string(sc_publisher)}
  product: {yaml_string(product)}
  # Trigger period per agent in seconds; 0 (the default) means no schedule. Measure a run first.
  cadence_seconds: {{}}
  max_items: {max_items}

backend: [{", ".join(backend)}]

# Microsoft Perception: an incident with this tag, or owned by a name in the list
# perception_agent_owners, is never re-triaged.
perception:
  agent_tag: {yaml_string(agent_tag)}

# Alerts younger than this are left alone, so the Triage Agent and the Sentinel sync act first.
triage:
  min_alert_age_minutes: {int(age)}

# Datasets not listed use their default adapter. null turns one off. See docs/datasets.md.
datasets:
{ledger_block}  detection_catalogue: null
  cases: {cases_entry}

# Reference lists: {{watchlist: Alias}}, {{values: [...]}} or {{query: ...}}. See docs/profiles.md.
lists:
  perception_agent_owners: {{values: [{", ".join(yaml_string(o) for o in owners)}]}}
  perception_triage_titles: {{values: [{", ".join(yaml_string(x) for x in titles)}]}}
  # Incidents the shift handover counts but never names (Insider Risk, HR): not listed, so empty.
  # Give a query that returns their ids as Value; never null. See docs/profiles.md.
{block}""",
        encoding="utf-8",
    )

    print(f"\nCreated profiles/{name}.yaml")
    print(f"  app id namespace {namespace}")
    if any("needs a login" in n for n in docs_notes) and not overrides:
        print("\n  Your standards are not reachable by web search, and you kept the Libre DevOps")
        print("  knowledge packs, so these agents will enforce those rather than yours. To fix it:")
        print("    1. put your documents in m365/knowledge/local/ (gitignored) as .txt, .pdf or .docx")
        print(f"    2. list them under agent_overrides in profiles/{name}.yaml, prefixed local/")
        print("  See docs/knowledge.md. The commented block at the bottom of the profile shows how.")
    elif overrides:
        grounded = ", ".join(sorted(overrides))
        print(f"\n  Grounded in your own documents: {grounded}.")
        print("  Anything not listed there keeps the Libre DevOps standards.")

    if "example.invalid" in target.read_text(encoding="utf-8"):
        print("  note: some URLs are placeholders on example.invalid, fine for Agent Builder,")
        print("        replace them before publishing an app package")
    if not args.brief:
        print(f"\nNext:  just package {name}")
        print(f"       then open build/{name}/m365/premium/terraform-author/BUILD-GUIDE.md\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
