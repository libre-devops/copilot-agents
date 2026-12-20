"""The short BUILD-GUIDE.md written next to each rendered manifest."""

from __future__ import annotations

from .common import AGENTS_DIR, MANIFEST_NAME

LEARN = "https://learn.microsoft.com/en-us/copilot/security"
LINKS = {
    "upload": f"{LEARN}/developer/build-agent-manifest",
    "yaml": f"{LEARN}/developer/build-agent-yaml-file",
    "identity": f"{LEARN}/agents-overview",
    "cost": f"{LEARN}/developer/cost-considerations",
    "usage": f"{LEARN}/manage-usage",
    "roles": f"{LEARN}/authentication",
}

TARGET_ACCESS = {
    "Sentinel": "Microsoft Sentinel Reader (Azure RBAC) on the workspace in the setup settings",
    "Defender": (
        "Defender XDR unified RBAC read access to advanced hunting data, "
        "for example Security data basics (read)"
    ),
    "SentinelDataLake": "read access to the Microsoft Sentinel data lake",
    "LogAnalytics": "read access to the Log Analytics workspace (this target's settings are not documented)",
    "Kusto": "read access to the Kusto database in the skill settings",
}


def _cell(text: object) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def build_guide(built, view: dict) -> str:
    manifest = built.manifest
    descriptor = manifest.get("Descriptor") or {}
    definition = (manifest.get("AgentDefinitions") or [{}])[0]
    name = definition.get("DisplayName") or descriptor.get("DisplayName") or built.id
    profile = view["id"]
    dist = f"dist/{profile}/security-copilot/{built.id}-{built.version}.yaml"
    lines = [
        f"# {name}: build guide",
        "",
        f"Generated from `{AGENTS_DIR.as_posix()}/{built.id}/agent.yaml` (version {built.version}) "
        "for profile "
        f"`{profile}`. Do not edit: change the source and render again.",
        "",
        "## Upload",
        "",
        "1. Open Security Copilot at https://securitycopilot.microsoft.com.",
        "2. Go to **Sources**, **Manage plugins**, **Custom**, **Upload plugin**, "
        f"and upload `{MANIFEST_NAME}` "
        f"(or `{dist}`). The **Build** page's **Upload a YAML manifest** card takes the same file.",
        "   A Contributor can upload only when an Owner allows Owners and Contributors "
        "to add custom plugins.",
        "3. Set the agent up under **Active agents**: enter the settings below "
        "and choose the account it runs as.",
        "",
        f"Sources: <{LINKS['upload']}>, <{LINKS['yaml']}>.",
        "",
        "## Setup settings",
        "",
    ]
    settings = descriptor.get("Settings") or []
    if settings:
        lines += ["| Setting | Label | What to enter |", "|---|---|---|"]
        for s in settings:
            lines.append(
                f"| `{s.get('Name')}` | {_cell(s.get('Label', ''))} | {_cell(s.get('Description', ''))} |"
            )
    else:
        lines.append("None.")
    lines += [
        "",
        "## Identity and permissions",
        "",
        "A custom agent runs as an existing user account chosen at setup: it uses that account's "
        "credentials and inherits its access and permissions while it is active. Creating an Entra "
        "agent identity is offered only for Microsoft-built agents. Use a dedicated account with only "
        "the roles below, protected by Conditional Access.",
        f"Source: <{LINKS['identity']}>.",
        "",
        "The account needs:",
        "",
    ]
    targets = sorted(set(built.targets.values()))
    for target in targets:
        lines.append(f"- {target} skills: {TARGET_ACCESS.get(target, 'read access to the target')}.")
    own = descriptor.get("Name")
    for skillset in definition.get("RequiredSkillsets") or []:
        if skillset != own:
            lines.append(f"- `{skillset}`: the roles and licences that plugin's own service needs.")
    if not targets and not [s for s in definition.get("RequiredSkillsets") or [] if s != own]:
        lines.append("- No data access beyond Security Copilot itself.")
    lines += ["", "## Schedule", ""]
    triggers = definition.get("Triggers") or []
    if triggers:
        lines += ["| Trigger | Period (seconds) | Fetch | Process |", "|---|---|---|---|"]
        for t in triggers:
            lines.append(
                f"| `{t.get('Name')}` | {t.get('DefaultPollPeriodSeconds', 0)} | "
                f"`{t.get('FetchSkill', '')}` | `{t.get('ProcessSkill', '')}` |"
            )
        lines += [
            "",
            "0 means the schedule is off: run the agent on demand. Set a cadence per agent in the profile "
            "(`security_copilot.cadence_seconds`).",
        ]
    max_items = view["security_copilot"].get("max_items")
    lines += [
        "",
        "## Cost",
        "",
        "Building and uploading spend no SCUs. Every test run and every agent run does, and there is no "
        "per-agent cap: the controls are the schedule, pausing the agent and the capacity's overage limit.",
        f"Each fetch returns at most {max_items} items per run (`security_copilot.max_items`). "
        "Measure the cost per run in your tenant (the average of three to five runs, rounded up) before "
        "you turn a schedule on.",
        f"Sources: <{LINKS['cost']}>, <{LINKS['usage']}>.",
    ]
    if built.off:
        lines += ["", "## Not configured in this profile", ""]
        for r in built.off:
            lines.append(f"- `{r.name}` ({r.kind}): {r.reason}.")
        if built.removed:
            lines.append(f"- Skills removed at render time: {', '.join(f'`{s}`' for s in built.removed)}.")
    return "\n".join(lines) + "\n"
