"""Render `security-copilot/agents/<id>/agent.yaml` into the manifest the platform takes.

The source is the manifest in the platform's own shape (Descriptor, SkillGroups,
AgentDefinitions) plus a `version` key and four render-time substitutions:

- a value that is exactly "{{file:<path>}}" becomes that file's rendered contents. The path is
  relative to the agent's folder and may be a file, a folder or a glob (a folder or glob joins
  every file but README.md in name order, a blank line between files). An included file may
  include others inline with {{file:<path>}}, relative to its own folder;
- {{profile.<dotted path>}} anywhere becomes the profile value;
- {{dataset:<name>}} in KQL becomes the profile's adapter for the dataset, in parentheses;
- {{list:<name>}} in KQL becomes the profile's reference list, a one-column `Value` table.

Then the renderer removes every skill that reads a dataset or list the profile turns off (and
its ChildSkills entries, and every {{if skill:<name>}} block, see conditions.py), fills
{{not_configured}}, writes every DefaultValue as a string, sets each KQL skill's Target from what it
reads (Sentinel targets take their workspace from Descriptor.Settings), and normalises the shape
to what the portal's own export writes: `Format: Agent`, `DefaultPollPeriodSeconds`.
"""

from __future__ import annotations

import copy
import glob
import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import yamlout
from .common import (
    AGENTS_DIR,
    DASHES,
    DATASET_RE,
    FILE_ANY_RE,
    FILE_INLINE_RE,
    FILE_RE,
    GUIDE_NAME,
    LIST_RE,
    MANIFEST_NAME,
    NEUTRAL,
    NOT_CONFIGURED_RE,
    PROMPTBOOKS_OUT,
    REPO_PLACEHOLDER_RE,
    SEMVER_RE,
    SENTINEL_SETTINGS,
    ScaError,
    agent_ids,
    read_yaml,
    rel,
    substitute_profile,
)
from .conditions import apply_conditions
from .datasets import Dataset, Resolution, canonical_table, load_datasets, resolve_dataset, resolve_list

ALL_CONFIGURED = "All datasets this agent reads are configured in this deployment."

SENTINEL_SETTING_TEXT = {
    "TenantId": ("Tenant ID", "Microsoft Entra tenant ID of the Microsoft Sentinel workspace."),
    "SubscriptionId": (
        "Subscription ID",
        "Azure subscription ID that holds the Microsoft Sentinel workspace.",
    ),
    "ResourceGroupName": ("Resource group", "Resource group that holds the Microsoft Sentinel workspace."),
    "WorkspaceName": ("Workspace name", "Name of the Log Analytics workspace Microsoft Sentinel runs on."),
}


def not_configured_line(name: str) -> str:
    return f"Not assessed: {name} is not configured in this deployment."


@dataclass
class SkillInfo:
    name: str
    format: str
    datasets: list[str] = field(default_factory=list)
    lists: list[str] = field(default_factory=list)
    source_template: str | None = None  # after file includes, before any substitution
    declared_target: str | None = None  # Settings.Target in the source, if any
    list_resolutions: dict[str, Resolution] = field(default_factory=dict)  # per skill: follows its target


@dataclass
class BuiltAgent:
    id: str
    version: str
    source: dict  # after file includes, before substitution
    skills: dict[str, SkillInfo]
    resolutions: dict[tuple[str, str], Resolution]
    manifest: dict | None = None
    text: str | None = None
    skipped: str | None = None
    removed: list[str] = field(default_factory=list)
    targets: dict[str, str] = field(default_factory=dict)
    kql: dict[str, str] = field(default_factory=dict)  # test mode: skill name -> KQL
    tables: dict[str, list[dict]] = field(default_factory=dict)  # test mode: canonical tables

    def reads(self, info: SkillInfo) -> list[Resolution]:
        """What one skill reads: its datasets, then its lists as resolved for its target."""
        return [self.resolutions[("dataset", n)] for n in info.datasets] + [
            info.list_resolutions[n] for n in info.lists
        ]

    @property
    def off(self) -> list[Resolution]:
        found: dict[tuple[str, str], Resolution] = {}
        for r in list(self.resolutions.values()) + [
            r for info in self.skills.values() for r in info.list_resolutions.values()
        ]:
            if not r.on:
                found.setdefault((r.name, r.kind), r)
        return [found[k] for k in sorted(found)]


def map_strings(node: Any, fn: Callable[[str], Any]) -> Any:
    if isinstance(node, dict):
        return {k: map_strings(v, fn) for k, v in node.items()}
    if isinstance(node, list):
        return [map_strings(v, fn) for v in node]
    if isinstance(node, str):
        return fn(node)
    return node


def iter_strings(node: Any):
    if isinstance(node, dict):
        for v in node.values():
            yield from iter_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from iter_strings(v)
    elif isinstance(node, str):
        yield node


def iter_skills(manifest: dict):
    for group in manifest.get("SkillGroups") or []:
        if not isinstance(group, dict):
            continue
        for skill in group.get("Skills") or []:
            if isinstance(skill, dict):
                yield group, skill


MAX_INCLUDE_DEPTH = 5


def _matches(spec: str, base: Path, root: Path, where: str) -> list[Path]:
    pattern = spec.strip()
    path = base / pattern
    if any(ch in pattern for ch in "*?["):
        found = [Path(p) for p in glob.glob(str(path))]
    elif path.is_dir():
        found = list(path.iterdir())
    elif path.is_file():
        found = [path]
    else:
        raise ScaError(f"{where}: {{{{file:{spec}}}}} not found ({rel(path, root)})")
    # A folder's README describes the folder; it is never part of what the agent reads.
    matches = sorted(p for p in found if p.is_file() and p.name != "README.md" and not p.name.startswith("."))
    if not matches:
        raise ScaError(f"{where}: {{{{file:{spec}}}}} matches no file")
    for match in matches:
        try:
            match.resolve().relative_to(root.resolve())
        except ValueError:
            raise ScaError(f"{where}: {{{{file:{spec}}}}} points outside the repository") from None
    return matches


def _read_include(spec: str, base: Path, root: Path, where: str, depth: int = 0) -> str:
    """The text of a file, a folder (every file but README.md) or a glob, joined by a blank line.
    An included file may include others inline, relative to its own folder."""
    if depth > MAX_INCLUDE_DEPTH:
        raise ScaError(f"{where}: {{{{file:{spec}}}}} is nested more than {MAX_INCLUDE_DEPTH} deep")
    texts = []
    for path in _matches(spec, base, root, where):
        text = path.read_text(encoding="utf-8-sig").strip("\n")
        text = FILE_INLINE_RE.sub(
            lambda m, parent=path.parent: _read_include(m.group(1), parent, root, where, depth + 1), text
        )
        texts.append(text)
    return "\n\n".join(texts)


def _include_files(raw: dict, agent_dir: Path, root: Path, where: str) -> dict:
    def include(value: str) -> str:
        match = FILE_RE.match(value.strip())
        if match:
            return _read_include(match.group(1), agent_dir, root, where)
        if FILE_ANY_RE.search(value):
            raise ScaError(f"{where}: a {{{{file:...}}}} placeholder must be the whole value")
        return value

    return map_strings(raw, include)


def _agent_cadence(view: dict, agent_id: str, where: str) -> int:
    value = (view["security_copilot"].get("cadence_seconds") or {}).get(agent_id, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ScaError(
            f"{where}: security_copilot.cadence_seconds.{agent_id} must be a whole number of seconds, "
            "0 or more"
        )
    return value


def _rename_skillset(manifest: dict, old: str, new: str) -> None:
    def ref(value: Any) -> Any:
        if isinstance(value, str) and value.startswith(old + "."):
            return new + value[len(old) :]
        return value

    for _, skill in iter_skills(manifest):
        if isinstance(skill.get("ChildSkills"), list):
            skill["ChildSkills"] = [ref(c) for c in skill["ChildSkills"]]
    for definition in manifest.get("AgentDefinitions") or []:
        if not isinstance(definition, dict):
            continue
        if isinstance(definition.get("RequiredSkillsets"), list):
            definition["RequiredSkillsets"] = [
                new if s == old else s for s in definition["RequiredSkillsets"]
            ]
        if "PromptSkill" in definition:
            definition["PromptSkill"] = ref(definition["PromptSkill"])
        for trigger in definition.get("Triggers") or []:
            if isinstance(trigger, dict):
                for key in ("FetchSkill", "ProcessSkill"):
                    if key in trigger:
                        trigger[key] = ref(trigger[key])


def _local(ref: Any, skillset: str) -> str | None:
    """The local skill name a `Skillset.Skill` reference points at, if it is this manifest's."""
    if isinstance(ref, str) and ref.startswith(skillset + "."):
        return ref[len(skillset) + 1 :]
    return None


def build_agent(
    agent_id: str, root: Path, view: dict, datasets: dict[str, Dataset], *, test_mode: bool = False
) -> BuiltAgent:
    """Render one agent in memory. Raises ScaError on anything that cannot ship."""
    where = f"{AGENTS_DIR.as_posix()}/{agent_id}"
    agent_dir = root / AGENTS_DIR / agent_id
    raw = read_yaml(agent_dir / "agent.yaml")
    if not isinstance(raw, dict):
        raise ScaError(
            f"{where}/agent.yaml: expected a map with Descriptor, SkillGroups and AgentDefinitions"
        )
    raw = copy.deepcopy(raw)
    version = raw.pop("version", None)
    if version is None or not SEMVER_RE.match(str(version)):
        raise ScaError(
            f"{where}/agent.yaml: version must be a semantic version such as 1.0.0, got {version!r}"
        )
    version = str(version)
    for key in ("Descriptor", "SkillGroups", "AgentDefinitions"):
        if key not in raw:
            raise ScaError(f"{where}/agent.yaml: missing {key}")

    source = _include_files(raw, agent_dir, root, where)
    manifest = map_strings(copy.deepcopy(source), lambda s: substitute_profile(s, view, where))

    # What each skill reads.
    skills: dict[str, SkillInfo] = {}
    source_skills = {s.get("Name"): s for _, s in iter_skills(source)}
    for group, skill in iter_skills(manifest):
        name = str(skill.get("Name"))
        fmt = str(group.get("Format", "")).upper()
        info = SkillInfo(name, fmt)
        template = (skill.get("Settings") or {}).get("Template") if fmt == "KQL" else None
        if fmt == "KQL":
            declared = (skill.get("Settings") or {}).get("Target")
            info.declared_target = declared if isinstance(declared, str) and declared else None
        if isinstance(template, str):
            info.datasets = list(dict.fromkeys(DATASET_RE.findall(template)))
            info.lists = list(dict.fromkeys(LIST_RE.findall(template)))
            src_template = ((source_skills.get(name) or {}).get("Settings") or {}).get("Template")
            info.source_template = src_template if isinstance(src_template, str) else None
        for text in iter_strings(skill):
            if text is not template and (DATASET_RE.search(text) or LIST_RE.search(text)):
                raise ScaError(
                    f"{where}: skill {name}: {{{{dataset:...}}}} and {{{{list:...}}}} "
                    "belong only in a KQL Template"
                )
        if name in skills:
            raise ScaError(f"{where}: two skills are named {name}")
        skills[name] = info

    resolutions: dict[tuple[str, str], Resolution] = {}
    for info in skills.values():
        for name in info.datasets:
            if ("dataset", name) not in resolutions:
                try:
                    resolutions[("dataset", name)] = resolve_dataset(name, datasets, view)
                except ScaError as exc:
                    raise ScaError(f"{where}: skill {info.name}: {exc}") from None
    # A list follows the target of the skill that reads it: its datasets' target, else the
    # skill's declared Target. Two datasets on different targets fail later, with the details.
    list_cache: dict[tuple[str, str | None], Resolution] = {}
    for info in skills.values():
        targets = {
            resolutions[("dataset", n)].target
            for n in info.datasets
            if resolutions[("dataset", n)].on and resolutions[("dataset", n)].target not in (None, NEUTRAL)
        }
        hint = next(iter(targets)) if len(targets) == 1 else (None if targets else info.declared_target)
        for name in info.lists:
            if (name, hint) not in list_cache:
                try:
                    list_cache[(name, hint)] = resolve_list(name, datasets, view, target=hint)
                except ScaError as exc:
                    raise ScaError(f"{where}: skill {info.name}: {exc}") from None
            info.list_resolutions[name] = list_cache[(name, hint)]

    built = BuiltAgent(agent_id, version, source, skills, resolutions)
    known = set(skills)
    if test_mode:
        manifest = map_strings(manifest, lambda s: apply_conditions(s, known, known, where))
        _test_mode(built, manifest, datasets, where)
        return built

    skillset = str((manifest.get("Descriptor") or {}).get("Name", ""))
    off_by_skill = {info.name: [r for r in built.reads(info) if not r.on] for info in skills.values()}
    removed = sorted(name for name, off in off_by_skill.items() if off)
    built.removed = removed

    for definition in manifest.get("AgentDefinitions") or []:
        refs = [definition.get("PromptSkill")]
        for trigger in definition.get("Triggers") or []:
            refs += [trigger.get("FetchSkill"), trigger.get("ProcessSkill")]
        for ref in refs:
            local = _local(ref, skillset)
            if local in removed:
                reads = ", ".join(sorted({r.name for r in off_by_skill[local]}))
                built.skipped = f"{ref} reads {reads}, which this profile does not configure"
                return built

    # Build-time removal.
    for group in manifest.get("SkillGroups") or []:
        if isinstance(group.get("Skills"), list):
            group["Skills"] = [s for s in group["Skills"] if s.get("Name") not in removed]
    manifest["SkillGroups"] = [
        g
        for g in manifest.get("SkillGroups") or []
        if not (isinstance(g.get("Skills"), list) and not g["Skills"])
    ]
    for _, skill in iter_skills(manifest):
        if isinstance(skill.get("ChildSkills"), list) and removed:
            kept = [
                c for c in skill["ChildSkills"] if c not in removed and _local(c, skillset) not in removed
            ]
            if kept:
                skill["ChildSkills"] = kept
            else:
                del skill["ChildSkills"]
    # {{if skill:X}} blocks go with their skill.
    present = known - set(removed)
    manifest = map_strings(manifest, lambda s: apply_conditions(s, present, known, where))

    # Datasets, lists and targets.
    need_sentinel = False
    for _, skill in iter_skills(manifest):
        info = skills[str(skill.get("Name"))]
        if info.format != "KQL":
            continue
        settings = skill.setdefault("Settings", {})
        reads = built.reads(info)
        template = settings.get("Template")
        if isinstance(template, str):
            template = DATASET_RE.sub(lambda m: resolutions[("dataset", m.group(1))].expression, template)
            template = LIST_RE.sub(
                lambda m, info=info: info.list_resolutions[m.group(1)].expression, template
            )
            settings["Template"] = template
        targets = sorted({r.target for r in reads if r.target and r.target != NEUTRAL})
        if len(targets) > 1:
            detail = ", ".join(f"{r.kind} {r.name} -> {r.target}" for r in reads)
            raise ScaError(
                f"{where}: skill {info.name} mixes KQL targets ({detail}); one skill runs on one target"
            )
        declared = settings.get("Target")
        resolved = targets[0] if targets else None
        if declared and resolved and declared != resolved:
            raise ScaError(
                f"{where}: skill {info.name} declares Target {declared} "
                f"but its datasets resolve to {resolved}"
            )
        target = resolved or declared
        if not target:
            raise ScaError(
                f"{where}: skill {info.name} reads no dataset with a target, so set Settings.Target"
            )
        settings["Target"] = target
        built.targets[info.name] = target
        for r in reads:
            for key, value in r.settings.items():
                settings.setdefault(key, value)
        if target == "Sentinel":
            need_sentinel = True
            for key in SENTINEL_SETTINGS:
                settings.setdefault(key, "{{" + key + "}}")

    descriptor = manifest.setdefault("Descriptor", {})
    if need_sentinel:
        current = descriptor.get("Settings")
        if current is None:
            current = []
        if not isinstance(current, list):
            raise ScaError(f"{where}: Descriptor.Settings must be a list")
        have = {s.get("Name") for s in current if isinstance(s, dict)}
        for key in SENTINEL_SETTINGS:
            if key not in have:
                label, text = SENTINEL_SETTING_TEXT[key]
                current.append(
                    {
                        "Name": key,
                        "Label": label,
                        "Description": text,
                        "SettingType": "String",
                        "Required": True,
                    }
                )
        descriptor["Settings"] = current
        descriptor.setdefault("SupportedAuthTypes", ["None"])

    # {{not_configured}}.
    lines = [not_configured_line(r.name) for r in built.off]
    filler = "\n".join(lines) if lines else ALL_CONFIGURED
    manifest = map_strings(manifest, lambda s: NOT_CONFIGURED_RE.sub(lambda _m: filler, s))

    # Shape the portal export writes.
    for group in manifest.get("SkillGroups") or []:
        if str(group.get("Format", "")).upper() == "AGENT":
            group["Format"] = "Agent"
    sc = view["security_copilot"]
    descriptor = manifest["Descriptor"]
    prefix = sc["descriptor_prefix"]
    if skillset and not skillset.startswith(prefix):
        descriptor["Name"] = prefix + skillset
        _rename_skillset(manifest, skillset, descriptor["Name"])
        skillset = descriptor["Name"]
    cadence = _agent_cadence(view, agent_id, where)
    for definition in manifest.get("AgentDefinitions") or []:
        definition["Publisher"] = sc["publisher"]
        definition["Product"] = sc["product"]
        for trigger in definition.get("Triggers") or []:
            trigger.pop("DefaultPeriodSeconds", None)
            interactive = definition.get("PromptSkill") and trigger.get("ProcessSkill") == definition.get(
                "PromptSkill"
            )
            trigger["DefaultPollPeriodSeconds"] = 0 if interactive else cadence
    _string_defaults(manifest, where)

    manifest = map_strings(manifest, yamlout.normalise_text)
    for text in iter_strings(manifest):
        leftover = REPO_PLACEHOLDER_RE.search(text)
        if leftover:
            raise ScaError(
                f"{where}: unresolved placeholder near {text[leftover.start() : leftover.start() + 40]!r}"
            )
        for dash, label in DASHES.items():
            if dash in text:
                raise ScaError(f"{where}: an {label} in the rendered manifest: {text[:60]!r}")

    built.manifest = yamlout.order_manifest(manifest)
    header = (
        f"# Generated from {AGENTS_DIR.as_posix()}/{agent_id}/agent.yaml (version {version}) "
        f"for profile {view['id']}. Do not edit: change the source and render again.\n"
    )
    built.text = header + yamlout.dump(built.manifest)
    return built


def _string_defaults(manifest: dict, where: str) -> None:
    """Every DefaultValue is a string, also when the profile value behind it is a number."""
    holders = list((manifest.get("Descriptor") or {}).get("Settings") or [])
    for _, skill in iter_skills(manifest):
        holders += skill.get("Inputs") or []
    for definition in manifest.get("AgentDefinitions") or []:
        holders += definition.get("Settings") or []
    for item in holders:
        if not isinstance(item, dict) or "DefaultValue" not in item:
            continue
        value = item["DefaultValue"]
        if isinstance(value, bool):
            item["DefaultValue"] = "true" if value else "false"
        elif isinstance(value, int | float):
            item["DefaultValue"] = str(value)
        elif not isinstance(value, str):
            raise ScaError(
                f"{where}: {item.get('Name')} DefaultValue must be a string, number or true/false, "
                f"got {value!r}; leave the key out for no default"
            )


def _test_mode(built: BuiltAgent, manifest: dict, datasets: dict[str, Dataset], where: str) -> None:
    for _, skill in iter_skills(manifest):
        info = built.skills[str(skill.get("Name"))]
        if info.format != "KQL":
            continue
        template = (skill.get("Settings") or {}).get("Template")
        if not isinstance(template, str):
            continue
        text = DATASET_RE.sub(lambda m: m.group(1), template)
        text = LIST_RE.sub(lambda m: m.group(1), text)
        built.kql[info.name] = yamlout.normalise_text(text).rstrip() + "\n"
        for name in info.datasets:
            built.tables[name] = canonical_table(name, datasets, "dataset")
        for name in info.lists:
            built.tables[name] = canonical_table(name, datasets, "list")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_dataset_tests(
    root: Path, view: dict, datasets: dict[str, Dataset], out_dir: Path
) -> dict[str, str]:
    """Every adapter as `<name>.<backend>.kql`, and each profile query as `<name>.<profile>.kql`,
    with `tables.json` for the custom tables the adapters declare."""
    dest = out_dir / "datasets"
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    tables: dict[str, list[dict]] = {}

    def write(name: str, text: str) -> None:
        data = (yamlout.normalise_text(text).rstrip() + "\n").encode("utf-8")
        (dest / name).write_bytes(data)
        files[name] = _sha(data)

    for name, ds in sorted(datasets.items()):
        for backend, adapter in sorted(ds.adapters.items()):
            if not isinstance(adapter, dict):
                continue
            where = f"datasets/{name}.yaml adapter {backend}"
            write(
                f"{name}.{backend}.kql", str(substitute_profile(str(adapter.get("query", "")), view, where))
            )
            for table, columns in (adapter.get("tables") or {}).items():
                tables[table] = [{"name": c["name"], "type": c["type"]} for c in columns]
    for section in ("datasets", "lists"):
        for name, entry in sorted((view.get(section) or {}).items()):
            if isinstance(entry, dict) and "query" in entry:
                where = f"profile {view['id']}: {section}.{name}"
                write(f"{name}.{view['id']}.kql", str(substitute_profile(str(entry["query"]), view, where)))
                for table, columns in (entry.get("tables") or {}).items():
                    tables[table] = [{"name": c["name"], "type": c["type"]} for c in columns]
    data = (json.dumps(dict(sorted(tables.items())), indent=2) + "\n").encode("utf-8")
    (dest / "tables.json").write_bytes(data)
    files["tables.json"] = _sha(data)
    return files


def render_agents(
    profile_view_: dict,
    root: Path,
    out_dir: Path,
    *,
    agents: list[str] | None = None,
    test_mode: bool = False,
) -> list[dict]:
    from .guide import build_guide

    root = Path(root)
    out_dir = Path(out_dir)
    view = profile_view_
    datasets = load_datasets(root)
    available = agent_ids(root)
    selected = list(agents) if agents else available
    if PROMPTBOOKS_OUT in available:
        raise ScaError(f"{AGENTS_DIR.as_posix()}/{PROMPTBOOKS_OUT}: this folder name is kept for promptbooks")
    unknown = [a for a in selected if a not in available]
    if unknown:
        raise ScaError(
            f"unknown Security Copilot agent(s): {', '.join(unknown)}; available: {', '.join(available)}"
        )

    built_all = [build_agent(a, root, view, datasets, test_mode=test_mode) for a in selected]

    entries: list[dict] = []
    for built in built_all:
        dest = out_dir / built.id
        if dest.is_dir():
            shutil.rmtree(dest)
        entry: dict[str, Any] = {
            "id": built.id,
            "platform": "security-copilot",
            "version": built.version,
            "profile": view["id"],
            "dir": rel(dest, root),
            "test_mode": test_mode,
        }
        if built.skipped:
            entry.update(status="skipped", reason=built.skipped, files={})
            entries.append(entry)
            continue
        dest.mkdir(parents=True, exist_ok=True)
        files: dict[str, str] = {}
        if test_mode:
            for skill, text in sorted(built.kql.items()):
                data = text.encode("utf-8")
                (dest / f"{skill}.kql").write_bytes(data)
                files[f"{skill}.kql"] = _sha(data)
            data = (json.dumps(dict(sorted(built.tables.items())), indent=2) + "\n").encode("utf-8")
            (dest / "tables.json").write_bytes(data)
            files["tables.json"] = _sha(data)
        else:
            data = built.text.encode("utf-8")
            (dest / MANIFEST_NAME).write_bytes(data)
            files[MANIFEST_NAME] = _sha(data)
            guide = build_guide(built, view).encode("utf-8")
            (dest / GUIDE_NAME).write_bytes(guide)
            files[GUIDE_NAME] = _sha(guide)
        entry.update(
            status="rendered",
            files=files,
            skills=sorted(built.skills),
            removed_skills=built.removed,
            not_configured=[r.name for r in built.off] if not test_mode else [],
            targets=dict(sorted(built.targets.items())),
        )
        entries.append(entry)

    if not agents and out_dir.is_dir():
        # Whole render: whatever it did not write must not linger in a committed rendered/ tree.
        # Promptbooks clear their own folder, and the caller owns inventory.json.
        keep = {e["id"] for e in entries if e["status"] == "rendered"} | {PROMPTBOOKS_OUT, "inventory.json"}
        for path in sorted(p for p in out_dir.iterdir() if p.name not in keep):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    if test_mode:
        write_dataset_tests(root, view, datasets, out_dir)
    return entries
