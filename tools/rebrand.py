#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""Rebrand the whole repository for a fork, not just the agents it produces.

`new-profile` brands the agents. This brands the repository: the README, the docs, the licence, the
tracked profiles, the agent READMEs, the Security Copilot skillset prefix, publisher and product, and
every reference to Libre DevOps in prose. It is for the moment just after you fork, before anyone
has built anything.

Do not run it on a checkout whose agents are already installed. It changes the app id namespace, so
every Microsoft 365 agent id changes, and it changes agent and skillset names. Installed agents do
not follow: they would have to be rebuilt and reshared.

Replacements happen in a single regex pass, so a value you supply is never itself rewritten. That
matters more than it sounds: replacing "Libre DevOps" with "Waldo Corp" and then replacing "ldo"
would otherwise turn it into "Wacm Corp". References to projects the fork still depends on (the
ldo CLI on PyPI, azure-soc-accelerator, xdr-detections) are kept as they are.

Usage:
    uv run tools/rebrand.py                 # ask, preview, confirm
    uv run tools/rebrand.py --dry-run       # show what would change and stop
    uv run tools/rebrand.py --force --org "Acme Corp" --slug acme ...   # no questions

A copy of every file it changes is written to .rebrand-backup/ first, unless the tree is a clean
git checkout where `git checkout .` already does the job.

Exit codes: 0 done or declined, 1 a step failed, 2 usage.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Generated, fetched or vendored content. rendered/ is rebuilt at the end; m365/knowledge/*.txt are
# other people's documents and rewriting their text would falsify them, and ATTRIBUTION.md names
# who holds their copyright; schema/microsoft/ holds Microsoft's schemas byte for byte, checked by
# hash.
SKIP_DIRS = {
    ".git", ".venv", "build", "dist", "node_modules", "__pycache__", "rendered", ".rebrand-backup",
    ".cache", ".pytest_cache", ".ruff_cache",
}
# This file must exclude itself: its mapping keys are the literal strings it searches for, so
# rewriting them would destroy the tool on first use.
SKIP_FILES = {"uv.lock", "rebrand.py"}
TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".toml", ".py", ".json", ".txt", ".cfg", ".ini", ".kql", ".just", ""}
SOURCES = "m365/knowledge/sources.yaml"
ATTRIBUTION = "m365/knowledge/ATTRIBUTION.md"
# Profiles a fork publishes under its own name. example.yaml is a fictional organisation already.
FORK_PROFILES = ("default.yaml", "azure-soc-accelerator.yaml")

# Kept exactly as written: projects a fork still uses, which do not move when the fork is renamed.
# tools/lint.py skips the same names in its brand leakage check. The ldo CLI (libre-devops-helpers
# on PyPI) keeps its command, its --ldo flag and its LDO override, wherever they are written.
PROTECTED = [
    # The package, its pinned version (a literal or a workflow expression) and its command.
    r"libre-devops-helpers(?:==(?:\$\{\{[^}\n]*\}\}|[^\s\"'`]+))?(?:\s+ldo\b)?",
    r"libre-devops/ldo-cli",
    r"\bldo-cli\b",
    r"\bLDO_VERSION\b",
    # The LDO override: a shell assignment, just's env("LDO", ...) and a workflow env key.
    r"\bLDO=\"[^\"\n]*\"",
    r"env\(\"LDO\"",
    r"\bLDO:[ \t]+uvx?\b[^\n]*",
    r"`LDO`",  # in backticks, prose always means the override variable
    # The --ldo flag of tools/sca, its argparse field and the just variable behind it.
    r"--ldo\b(?:\s+\"[^\"\n]*\")?",
    r"\bargs\.ldo\b",
    r"\bsca_ldo\b",
    # Prose naming the command.
    r"`?\bldo`?(?=\s+(?:copilot|xdr|CLI|command|release|runs|matches)\b)",
    r"libre-devops/azure-soc-accelerator",
    r"libre-devops/xdr-detections",
]
# Lines that install, run or override the ldo CLI. A rebrand must leave each one exactly as it was.
CLI_LINE = re.compile(r"libre-devops-helpers|--ldo\b|env\(\"LDO\"|\bLDO=|\bLDO:[ \t]+uvx?\b")


def tracked_files(include_sources: bool) -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if set(rel.parts) & SKIP_DIRS or rel.name in SKIP_FILES:
            continue
        if rel.parts[:2] == ("m365", "knowledge") and rel.suffix == ".txt":
            continue
        if rel.parts[:2] == ("schema", "microsoft"):
            continue
        if rel.as_posix() == SOURCES and not include_sources:
            continue
        if rel.as_posix() == ATTRIBUTION:
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {"justfile", "LICENSE"}:
            continue
        files.append(path)
    return sorted(files)


def repo_state() -> tuple[str, str]:
    """How recoverable is this checkout? Not everyone arrives here by cloning.

    Copying an unpacked zip into an existing repository is a perfectly normal way to adopt this,
    and it leaves a dirty tree that has nothing to do with the rebrand. What matters is that the
    rewrite can be undone, and a backup provides that whether or not git does.
    """
    try:
        inside = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True, text=True
        )
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return "none", "not a git repository"
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        if dirty:
            return "dirty", f"{len(dirty.splitlines())} uncommitted change(s)"
        return "clean", "clean working tree"
    except (OSError, subprocess.SubprocessError):
        return "none", "git unavailable"


def back_up(paths: list[Path]) -> Path:
    """Copy every file about to change, so undo never depends on git."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    root = ROOT / ".rebrand-backup" / stamp
    for path in paths:
        target = root / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return root


def ask(prompt: str, default: str, given: str | None) -> str:
    if given is not None:
        return given
    try:
        answer = input(f"  {prompt}\n    [{default}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  cancelled")
        raise SystemExit(0) from None
    return answer or default


def confirm(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    try:
        answer = input(f"  {prompt} {suffix}: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\n  cancelled")
        raise SystemExit(0) from None
    if not answer:
        return default
    return answer.startswith("y")


def build_mapping(values: dict[str, str]) -> dict[str, str]:
    """Longest keys first, so the alternation prefers the most specific match."""
    mapping = {
        "libredevops.org": values["domain"],
        "libre-devops": values["slug"],
        "Libre DevOps": values["org"],
        "LibreDevOps": values["prefix"],
        "libredevops": values["slug"].replace("-", ""),
        "LDO": values["short"],
        # The PowerShell cmdlet prefix, LDO -> Ldo, as new_profile derives it.
        "Ldo": values["short"].capitalize(),
        "ldo": values["infix"],
        "Craig Thacker": values["author"],
        "craigthackerx@gmail.com": values["email"],
    }
    return {k: v for k, v in mapping.items() if v and k != v}


def broken_cli_lines(original: str, updated: str) -> list[str]:
    """Lines that install, run or override the ldo CLI and did not survive a rewrite unchanged."""
    before = [line for line in original.splitlines() if CLI_LINE.search(line)]
    after = [line for line in updated.splitlines() if CLI_LINE.search(line)]
    if before == after:
        return []
    return [line.strip() for line in before if line not in after] or [line.strip() for line in before]


def rewrite(text: str, mapping: dict[str, str]) -> tuple[str, int]:
    if not mapping:
        return text, 0
    keys = "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True))
    pattern = re.compile(f"(?P<keep>{'|'.join(PROTECTED)})|(?P<swap>{keys})")
    count = 0

    def swap(match: re.Match[str]) -> str:
        nonlocal count
        if match.group("keep"):
            return match.group(0)
        count += 1
        return mapping[match.group(0)]

    return pattern.sub(swap, text), count


def rebrand_profile(
    path: Path, namespace: uuid.UUID, prefix: str, product: str, registry_namespace: str
) -> None:
    """New app id namespace, no pinned ids, the registry namespace and the Security Copilot names.

    A fork must not claim the upstream app ids: with a new namespace and no pins, every agent id
    derives fresh and cannot collide with an agent someone installed from upstream.
    """
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^app_id_namespace: .*$", f"app_id_namespace: {namespace}", text, flags=re.M)
    text = re.sub(r"^app_ids:\n(?:  .*\n|\n(?=  ))*", "app_ids: {}\n", text, flags=re.M)
    text = re.sub(r"^(  descriptor_prefix: ).*$", rf"\g<1>{prefix}", text, flags=re.M)
    text = re.sub(r"^(  product: ).*$", lambda m: f'{m.group(1)}"{product}"', text, flags=re.M)
    text = re.sub(r"^(  registry_namespace: ).*$", rf"\g<1>{registry_namespace}", text, flags=re.M)
    text = re.sub(
        r"^(  registry_url: registry\.terraform\.io/namespaces/).*$",
        rf"\g<1>{registry_namespace}",
        text,
        flags=re.M,
    )
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebrand this repository for a fork.")
    parser.add_argument("--dry-run", action="store_true", help="show what would change and stop")
    parser.add_argument("--force", action="store_true", help="skip the confirmations")
    parser.add_argument("--no-render", action="store_true", help="do not re-render at the end")
    for name, what in (
        ("org", "organisation name, replacing 'Libre DevOps'"),
        ("slug", "GitHub organisation, replacing 'libre-devops'"),
        ("registry-namespace", "Terraform registry namespace for module sources (default: the slug)"),
        ("domain", "domain, replacing 'libredevops.org'"),
        ("short", "short prefix for agent names, replacing 'LDO'"),
        ("infix", "lower case product code, replacing 'ldo'"),
        ("prefix", "Security Copilot skillset prefix, replacing 'LibreDevOps'"),
        ("product", "Security Copilot product name, replacing 'Copilot Agents'"),
        ("author", "copyright holder"),
        ("email", "contact email"),
    ):
        parser.add_argument(f"--{name}", help=what)
    parser.add_argument(
        "--repoint-sources",
        choices=("yes", "no"),
        help="also rewrite m365/knowledge/sources.yaml (default: ask, or no with --force)",
    )
    args = parser.parse_args()

    print("\nRebrand this repository")
    print("=" * 23)
    print()
    print("  This rewrites the README, the docs, the licence, the tracked profiles, the Security")
    print("  Copilot names and every reference to Libre DevOps in prose. It is meant for the")
    print("  moment just after you fork.")
    print()
    print("  DO NOT run it if agents from this checkout are already installed. It issues a new")
    print("  app id namespace, so every agent id changes, and it changes agent and skillset names.")
    print("  Installed agents do not follow: they would need rebuilding and resharing.")
    print()

    state, detail = repo_state()
    if state == "clean":
        print(f"  Undo: {detail}, so `git checkout .` reverts everything.")
    else:
        print(f"  Undo: {detail}, so a copy of every file this changes is written to")
        print("  .rebrand-backup/<timestamp>/ before anything is touched.")
    print()

    if not args.dry_run and not args.force and not confirm("Understood, continue?"):
        print("\n  Nothing changed.\n")
        return 0

    print()
    org = ask("Organisation name, replacing 'Libre DevOps'", "Acme Corp", args.org)
    slug_default = re.sub(r"[^a-z0-9]+", "-", org.lower()).strip("-")
    slug = ask("GitHub organisation, replacing 'libre-devops'", slug_default, args.slug)
    domain = ask("Domain, replacing 'libredevops.org'", f"{slug.replace('-', '')}.example", args.domain)
    # Not asked with --force, so scripts written before this question keep working: the slug.
    given_namespace = args.registry_namespace
    if given_namespace is None and args.force:
        given_namespace = slug
    registry_namespace = re.sub(
        r"[./:\s]+",
        "-",
        ask("Terraform registry namespace for module sources", slug, given_namespace).strip(),
    ).strip("-") or slug
    short = ask("Short prefix for agent names, replacing 'LDO'", org.split()[0][:4].upper(), args.short)
    if len(short) > 7:
        # Agent names are "<short> <noun>" and also the app manifest short name, 30 characters.
        print(f"  The short prefix is {len(short)} characters; agent names allow 7. Use a shorter one.")
        return 2
    infix = ask("Lower case product code, replacing 'ldo'", short.lower()[:3], args.infix)
    prefix_raw = ask(
        "Security Copilot skillset prefix, replacing 'LibreDevOps' (letters and digits)",
        re.sub(r"[^A-Za-z0-9]", "", org) or "Custom",
        args.prefix,
    )
    prefix = re.sub(r"[^A-Za-z0-9]", "", prefix_raw) or "Custom"
    product = ask("Security Copilot product name, replacing 'Copilot Agents'", "Copilot Agents", args.product)
    author = ask("Copyright holder, replacing 'Craig Thacker'", org, args.author)
    email = ask("Contact email", f"hello@{domain}", args.email)

    if args.repoint_sources is not None:
        include_sources = args.repoint_sources == "yes"
    elif args.force:
        include_sources = False
    else:
        include_sources = confirm(
            "\n  Repoint m365/knowledge/sources.yaml at your own domain too?\n"
            "  Saying no keeps it fetching the Libre DevOps standards, which still work.\n"
            "  Saying yes gives you URLs that probably do not exist yet, so `just update-knowledge`\n"
            "  will fail until you fix them.\n  Repoint them?",
            default=False,
        )

    mapping = build_mapping(
        {
            "org": org, "slug": slug, "domain": domain, "short": short, "infix": infix,
            "prefix": prefix, "author": author, "email": email,
        }
    )

    print("\n  Replacing:")
    for key, value in sorted(mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        print(f"    {key:<24} -> {value}")

    changes: list[tuple[Path, int, str]] = []
    broken: list[str] = []
    for path in tracked_files(include_sources):
        try:
            original = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        updated, count = rewrite(original, mapping)
        if count:
            changes.append((path, count, updated))
            broken += [f"{path.relative_to(ROOT)}: {line}" for line in broken_cli_lines(original, updated)]

    if broken:
        print("\n  ERROR these values would rewrite how the ldo CLI is installed or run:", file=sys.stderr)
        for line in broken:
            print(f"    {line}", file=sys.stderr)
        print("  Nothing written. Add the form to PROTECTED in tools/rebrand.py.\n", file=sys.stderr)
        return 1

    if not changes:
        print("\n  Nothing to change.\n")
        return 0

    total = sum(c for _, c, _ in changes)
    print(f"\n  {total} replacement(s) across {len(changes)} file(s):")
    for path, count, _ in changes:
        print(f"    {str(path.relative_to(ROOT)):<52} {count}")

    if args.dry_run:
        print("\n  Dry run, nothing written.\n")
        return 0

    if not args.force and not confirm("\n  Write these changes?"):
        print("\n  Nothing changed.\n")
        return 0

    profiles = [ROOT / "profiles" / name for name in FORK_PROFILES if (ROOT / "profiles" / name).is_file()]
    backup = None
    if state != "clean":
        backup = back_up(sorted({p for p, _, _ in changes} | set(profiles)))
        print(f"\n  Backed up {len(changes)} file(s) to {backup.relative_to(ROOT)}")

    for path, _, updated in changes:
        path.write_text(updated, encoding="utf-8")
    if (ROOT / "AI.md").is_file():
        import ai_instructions  # noqa: PLC0415  (tools/ is on the path when run as a script)

        ai_instructions.write(ROOT)  # AGENTS.md is generated from the rebranded AI.md

    namespace = uuid.uuid5(uuid.NAMESPACE_DNS, f"{domain}/copilot-agents")
    for profile in profiles:
        rebrand_profile(profile, namespace, prefix, product, registry_namespace)
    print(f"\n  New app id namespace: {namespace}")
    print("  Cleared the pinned app ids, so every agent id derives fresh.")
    print(f"  Security Copilot skillsets are now named {prefix}<AgentName>, product {product!r}.")

    if not args.no_render:
        print("\n  Re-rendering:")
        if subprocess.call(["uv", "run", "tools/render.py"], cwd=ROOT) != 0:
            print("\n  Render failed. Review the changes, then run `uv run just validate`.")
            return 1

    print("\n  Done. Two things to check by hand:\n")
    print(f"    - The README logo block points at {domain}/assets/. Provide those images,")
    print("      or remove the <picture> block at the top of README.md.")
    if not include_sources:
        print("    - m365/knowledge/sources.yaml still fetches the Libre DevOps standards. Replace")
        print("      them with your own, or put documents in m365/knowledge/local/ and reference them.")
    else:
        print("    - m365/knowledge/sources.yaml now points at your domain. Fix the URLs before")
        print("      running `just update-knowledge`, or it will fail.")
    if backup is not None:
        print(f"\n  To undo:  cp -r {backup.relative_to(ROOT)}/. .")
        print("  Delete .rebrand-backup once you are happy.")
        print("\n  Then: uv run just validate.\n")
    else:
        print("\n  Then: git diff, uv run just validate, and commit.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
