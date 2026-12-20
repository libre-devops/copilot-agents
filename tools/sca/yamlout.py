"""Deterministic YAML: a fixed key order for the manifest's known keys, block scalars for every
multi-line string, no anchors or aliases, no line folding."""

from __future__ import annotations

from typing import Any

import yaml

# Known keys first, in this order; any other key follows in the order the source gave it.
KEY_ORDER: dict[str, list[str]] = {
    "root": ["Descriptor", "SkillGroups", "AgentDefinitions", "Settings", "WorkspaceId"],
    "Descriptor": [
        "Name",
        "DisplayName",
        "Description",
        "DescriptionForModel",
        "DescriptionDisplay",
        "Icon",
        "CatalogScope",
        "Enabled",
        "Prerequisites",
        "SupportedAuthTypes",
        "Authorization",
        "Settings",
    ],
    "SkillGroup": ["Format", "Settings", "Skills"],
    "Skill": [
        "Name",
        "DisplayName",
        "Description",
        "Interfaces",
        "Inputs",
        "Settings",
        "ChildSkills",
        "SuggestedPrompts",
        "ExamplePrompts",
    ],
    "Input": ["Name", "Description", "PlaceholderValue", "DefaultValue", "Required"],
    "SkillSettings": [
        "Target",
        "TenantId",
        "SubscriptionId",
        "ResourceGroupName",
        "WorkspaceName",
        "Cluster",
        "Database",
        "ModelName",
        "Model",
        "OrchestratorSkill",
        "Instructions",
        "TemplateFile",
        "TemplateUrl",
        "Template",
    ],
    "Setting": ["Name", "Label", "Description", "HintText", "SettingType", "Required"],
    "AgentDefinition": [
        "Name",
        "DisplayName",
        "Description",
        "Publisher",
        "Product",
        "RequiredSkillsets",
        "AgentSingleInstanceConstraint",
        "PromptSkill",
        "Settings",
        "Triggers",
        "PreviewState",
        "PublisherSource",
    ],
    "Trigger": [
        "Name",
        "DefaultPollPeriodSeconds",
        "DefaultPeriodSeconds",
        "FetchSkill",
        "ProcessSkill",
        "Settings",
    ],
    "SuggestedPrompt": ["Prompt", "Title", "Personas", "IsStarterAgent"],
}


def _ordered(mapping: dict, kind: str) -> dict:
    order = KEY_ORDER.get(kind, [])
    keys = [k for k in order if k in mapping] + [k for k in mapping if k not in order]
    return {k: mapping[k] for k in keys}


def order_manifest(manifest: dict) -> dict:
    """Return a copy of the manifest with every known mapping in its canonical key order."""
    out = _ordered(manifest, "root")
    if isinstance(out.get("Descriptor"), dict):
        desc = _ordered(out["Descriptor"], "Descriptor")
        if isinstance(desc.get("Settings"), list):
            desc["Settings"] = [
                _ordered(s, "Setting") if isinstance(s, dict) else s for s in desc["Settings"]
            ]
        out["Descriptor"] = desc
    groups = []
    for group in out.get("SkillGroups") or []:
        if not isinstance(group, dict):
            groups.append(group)
            continue
        group = _ordered(group, "SkillGroup")
        skills = []
        for skill in group.get("Skills") or []:
            if not isinstance(skill, dict):
                skills.append(skill)
                continue
            skill = _ordered(skill, "Skill")
            if isinstance(skill.get("Inputs"), list):
                skill["Inputs"] = [
                    _ordered(i, "Input") if isinstance(i, dict) else i for i in skill["Inputs"]
                ]
            if isinstance(skill.get("Settings"), dict):
                skill["Settings"] = _ordered(skill["Settings"], "SkillSettings")
            if isinstance(skill.get("SuggestedPrompts"), list):
                skill["SuggestedPrompts"] = [
                    _ordered(p, "SuggestedPrompt") if isinstance(p, dict) else p
                    for p in skill["SuggestedPrompts"]
                ]
            skills.append(skill)
        if "Skills" in group:
            group["Skills"] = skills
        groups.append(group)
    if "SkillGroups" in out:
        out["SkillGroups"] = groups
    definitions = []
    for definition in out.get("AgentDefinitions") or []:
        if not isinstance(definition, dict):
            definitions.append(definition)
            continue
        definition = _ordered(definition, "AgentDefinition")
        if isinstance(definition.get("Settings"), list):
            definition["Settings"] = [
                _ordered(s, "Setting") if isinstance(s, dict) else s for s in definition["Settings"]
            ]
        if isinstance(definition.get("Triggers"), list):
            definition["Triggers"] = [
                _ordered(t, "Trigger") if isinstance(t, dict) else t for t in definition["Triggers"]
            ]
        definitions.append(definition)
    if "AgentDefinitions" in out:
        out["AgentDefinitions"] = definitions
    return out


def normalise_text(text: str) -> str:
    """Trailing spaces and tabs stop PyYAML writing a block scalar, so strip and expand them."""
    if "\n" not in text:
        return text
    lines = [line.expandtabs(4).rstrip() for line in text.strip("\n").splitlines()]
    return "\n".join(lines).rstrip()


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:  # noqa: ARG002
        return True

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:  # noqa: ARG002
        # Indent lists under their key, as Microsoft's samples and the portal export do.
        return super().increase_indent(flow, False)


def _str(dumper: yaml.SafeDumper, value: str) -> yaml.Node:
    if "\n" in value:
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", value)


_Dumper.add_representer(str, _str)


def dump(data: Any) -> str:
    return yaml.dump(
        data,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=1_000_000,
        indent=2,
    )
