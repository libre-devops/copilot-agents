"""Agent Skills rules for Microsoft 365 skills (m365/skills/<skill>/).

A skill is a folder holding SKILL.md (YAML front matter, then instructions) plus optional
references/, scripts/ and assets/. tests/ and extract/ are for this repository only and never go in
a package. The limits are Microsoft's (https://learn.microsoft.com/en-us/plugins/declarative-agent-skills,
updated 19 November 2026, read 20 December 2026) and the Agent Skills specification
(https://agentskills.io/specification), plus two house rules from design 3.2: the description ends
"Skill version X.Y." and scripts live only in scripts/.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

MAX_SKILLS_PER_AGENT = 8
MAX_FILES_PER_AGENT = 350
MAX_DEPTH = 3
MAX_SKILL_MD = 20_000
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_NAME = 64
MAX_DESCRIPTION = 1024
MAX_COMPATIBILITY = 500

RESOURCE_SUFFIXES = {
    ".json", ".xml", ".yaml", ".yml", ".ini", ".config", ".utf8", ".docx", ".doc", ".docm", ".pdf",
    ".txt", ".rtf", ".md", ".ppt", ".pptx", ".ppsm", ".xlsx", ".xls", ".xlsm", ".csv", ".tsv",
    ".html", ".htm", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".log",
}
SCRIPT_SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".ts", ".mts", ".sh", ".bash"}
# Kept in the repository, never packaged: pytest for the scripts, and the scripts that build the
# skill's data from public sources.
NEVER_PACKAGED = {"tests", "extract", "__pycache__", ".pytest_cache", "node_modules"}
FRONT_MATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"Skill version (\d+)\.(\d+)\.$")


def packaged_files(skill_dir: Path) -> list[Path]:
    """The files that go into a package, relative to the skill folder, sorted.

    Leaves out tests/, extract/, caches and anything hidden (a dot file or dot folder).
    """
    files = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir)
        if rel.parts[0] in NEVER_PACKAGED or any(part.startswith(".") for part in rel.parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        files.append(rel)
    return files


def parse_front_matter(text: str) -> tuple[dict | None, str]:
    """Split SKILL.md into its front matter and body. Returns (None, message) when malformed."""
    if not text.startswith("---"):
        return None, "SKILL.md must start with YAML front matter between --- lines"
    parts = text.split("\n")
    try:
        end = next(i for i, line in enumerate(parts[1:], 1) if line.strip() == "---")
    except StopIteration:
        return None, "SKILL.md front matter has no closing --- line"
    try:
        data = yaml.safe_load("\n".join(parts[1:end])) or {}
    except yaml.YAMLError as exc:
        return None, f"SKILL.md front matter is not valid YAML: {exc}"
    if not isinstance(data, dict):
        return None, "SKILL.md front matter must be a mapping"
    return data, "\n".join(parts[end + 1 :])


def skill_version(skill_dir: Path) -> str | None:
    """X.Y from the description's trailing "Skill version X.Y.", or None."""
    md = skill_dir / "SKILL.md"
    if not md.is_file():
        return None
    data, _ = parse_front_matter(md.read_text(encoding="utf-8"))
    if not data:
        return None
    match = VERSION_RE.search(" ".join(str(data.get("description", "")).split()))
    return f"{match.group(1)}.{match.group(2)}" if match else None


def check_skill(skill_dir: Path, *, packaged: bool = False) -> tuple[list[str], list[str]]:
    """Check one skill folder. `packaged` is True for a rendered copy, which must hold no
    tests/, extract/ or hidden files at all."""
    errors: list[str] = []
    warnings: list[str] = []
    name = skill_dir.name
    md = skill_dir / "SKILL.md"
    if not md.is_file():
        return [f"{name}: SKILL.md is missing (it must sit at the root of the skill folder)"], []

    text = md.read_text(encoding="utf-8")
    if len(text) >= MAX_SKILL_MD:
        errors.append(f"{name}: SKILL.md is {len(text)} characters, it must be under {MAX_SKILL_MD}")

    data, body = parse_front_matter(text)
    if data is None:
        errors.append(f"{name}: {body}")
    else:
        unknown = sorted(set(data) - FRONT_MATTER_KEYS)
        if unknown:
            warnings.append(f"{name}: front matter keys outside the Agent Skills specification: {unknown}")
        skill_name = data.get("name")
        if not isinstance(skill_name, str) or not skill_name:
            errors.append(f"{name}: front matter name is missing")
        else:
            if len(skill_name) > MAX_NAME or not NAME_RE.match(skill_name):
                errors.append(
                    f"{name}: name {skill_name!r} must be 1 to {MAX_NAME} lower case letters, digits "
                    "and single hyphens, not starting or ending with a hyphen"
                )
            if skill_name != name:
                errors.append(f"{name}: name {skill_name!r} must equal the folder name {name!r}")
        description = data.get("description")
        if not isinstance(description, str) or not description.strip():
            errors.append(f"{name}: front matter description is missing")
        else:
            flat = " ".join(description.split())
            if len(flat) > MAX_DESCRIPTION:
                errors.append(
                    f"{name}: description is {len(flat)} characters, the limit is {MAX_DESCRIPTION}"
                )
            if not VERSION_RE.search(flat):
                errors.append(f'{name}: description must end "Skill version X.Y."')
        compatibility = data.get("compatibility")
        if compatibility is not None and len(str(compatibility)) > MAX_COMPATIBILITY:
            errors.append(f"{name}: compatibility is over {MAX_COMPATIBILITY} characters")
        metadata = data.get("metadata")
        if metadata is not None and not (
            isinstance(metadata, dict) and all(isinstance(v, str) for v in metadata.values())
        ):
            errors.append(f"{name}: metadata must be a map of strings")
        if not body.strip():
            errors.append(f"{name}: SKILL.md has no instructions after the front matter")

    if packaged:
        for path in sorted(skill_dir.rglob("*")):
            rel = path.relative_to(skill_dir)
            if rel.parts[0] in NEVER_PACKAGED or any(part.startswith(".") for part in rel.parts):
                errors.append(f"{name}: {rel.as_posix()} must not be in a package")

    for rel in packaged_files(skill_dir):
        where = f"{name}/{rel.as_posix()}"
        suffix = rel.suffix.lower()
        if suffix in SCRIPT_SUFFIXES:
            if rel.parts[0] != "scripts":
                errors.append(f"{where}: scripts belong in scripts/ only")
        elif suffix not in RESOURCE_SUFFIXES:
            errors.append(f"{where}: file type {suffix or '(none)'} is not supported in a skill")
        if len(rel.parts) - 1 > MAX_DEPTH:
            errors.append(f"{where}: folder depth {len(rel.parts) - 1}, the limit is {MAX_DEPTH}")
        size = (skill_dir / rel).stat().st_size
        if size > MAX_FILE_BYTES:
            errors.append(f"{where}: {size} bytes, the limit is {MAX_FILE_BYTES} per file")
    return errors, warnings


def check_agent_skills(agent_id: str, skill_dirs: list[Path]) -> list[str]:
    """Limits across all of one agent's skills."""
    errors = []
    if len(skill_dirs) > MAX_SKILLS_PER_AGENT:
        errors.append(f"{agent_id}: {len(skill_dirs)} skills, the limit is {MAX_SKILLS_PER_AGENT}")
    total = sum(len(packaged_files(d)) for d in skill_dirs if d.is_dir())
    if total > MAX_FILES_PER_AGENT:
        errors.append(
            f"{agent_id}: {total} files across its skills, the limit is {MAX_FILES_PER_AGENT}"
        )
    return errors
