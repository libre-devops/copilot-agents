# Changelog

All notable changes to this repository. Versions follow [Semantic Versioning](https://semver.org/).
A release tag `vX.Y.Z` must match a dated section here and the version in `pyproject.toml`; the
release workflow checks both.

## [1.0.0] - Unreleased

The first release with both platforms: Microsoft 365 Copilot and Microsoft Security Copilot agents
from one repository and one profile.

### Added

- Security Copilot agents: `detection-triage` (triggered, with `detection-triage-chat` for
  analysts), `shift-handover`, `detection-tuning`, `identity-hygiene` and `threat-hunting`. All
  read only, every schedule off by default. `detection-triage` skips what Microsoft Perception or
  an analyst already handled, through the `CheckHandledElsewhere` gate.
- Microsoft 365 agents: `security-helper` (policy answers, message checks, labels),
  `incident-explainer` (briefs per audience, notification deadlines) and `audit-evidence`
  (evidence plans per control).
- 15 Agent Skills (`m365/skills/`): `policy-answer`, `message-check`, `label-guide`,
  `incident-brief`, `stakeholder-messages`, `notification-clock`, `evidence-plan`,
  `evidence-index-check`, `rule-check`, `test-cases`, `kql-column-check`, `hunt-file`,
  `manifest-check`, `skill-check`, `scc-check`. Packaged in each app package and as one Agent
  Builder zip per skill. Reference data is extracted from public sources by each skill's
  `extract/` scripts, and every script has tests.
- `CodeInterpreter` on the six agents with skills, and a fallback in every skill for when its
  script cannot run.
- Logical datasets and reference lists, so the Security Copilot agents run on Defender, Sentinel or
  an organisation's own tables. Optional datasets for a SOAR ticket ledger, a detection catalogue
  and Defender cases, all off by default.
- Profile keys for the Security Copilot names and cost controls, the backend order, Microsoft
  Perception and triage timing, datasets and lists. A tracked `azure-soc-accelerator` profile.
- `tools/package.py`: `dist/<profile>/` with deterministic zips and `SHA256SUMS`.
- pytest for the tools and every skill script; every KQL case in the Kusto emulator.
- CI: actionlint, zizmor, the gate, `ldo copilot validate`, a rebrand of a scratch copy, a secret
  scan. Release workflow with an SBOM and GitHub artifact attestations.

### Changed

- Microsoft 365 agents come in two editions. Premium (`m365/premium/agents/`) is the main line, for
  users with a Microsoft 365 Copilot licence, and holds all 11 agents. Basic (`m365/basic/agents/`)
  is for Copilot Chat without a licence and has no agents yet. Output, packages and build guides
  are split by edition (`rendered/m365/<edition>/`, `dist/<profile>/m365/<edition>/`). Every agent
  keeps its app id. See `docs/editions.md`.
- Declarative agent 1.9 (was 1.8) and app manifest 1.31 (was 1.18, which has no schema). Every
  rendered file is validated against Microsoft's published schema as Draft 7.
- Store policy 1140.9 text rules are lint errors for Microsoft 365 agents, including "Answer in
  Bold" and "Do not print anything"; other forms of the listed verbs are warnings.
- One name per agent: the declarative agent name is also the app manifest short name, at most 30
  characters, and the linter fails a plugin `name_for_human` that differs. `package.short_name` is
  gone. Seven agents' short names change to their full agent name (for example `LDO Terraform`
  becomes `LDO Terraform Author`).
- Each Microsoft 365 agent declares the licence tier its edition allows: Premium `licence`, Basic
  what its capabilities need.
- Renamed, keeping their app ids so installed copies update in place:
  - `sentinel-rule-author` is now `detection-rule-author` (app id `5182cfed-0127-5f99-8b1d-d4cb5ea222b7`,
    pinned in the profiles because it was derived). It writes Defender custom detections as well
    as Sentinel analytics rules, each with test cases, through `rule-check`, `test-cases` and
    `kql-column-check`.
  - `agent-author` is now `agent-reviewer` (app id `67215524-85b2-4b5c-b516-cb02dfc69653`). It
    reviews Microsoft 365 and Security Copilot agents for data reach, writes and injection rules,
    through `manifest-check`, `skill-check` and `scc-check`.
- `kql-hunt-author` checks tables and columns against the current schema, including removed tables
  such as `AADSignInEventsBeta`, through `kql-column-check`, `hunt-file` and `test-cases`.
- The five carried-over agents (`terraform-author`, `logic-app-author`, `azure-infra-consultant`,
  `powershell-author`, `mde-exclusion-reviewer`) pass the new gate.
- Microsoft Perception agent identities are the list `perception_agent_owners`, not a profile key.
- Packages moved from `dist/` to `dist/<profile>/`; `just package` replaces `render --package`.
- `just rebrand` covers the Security Copilot names and takes every value as a flag.

### Removed

- `sentinel-rule-author` and `agent-author` under those names (see Changed), with the
  `sentinel/` fragments and `agent/instructions-craft.md`.
- 18 knowledge files no agent uses since the KQL, detection and agent authors moved their
  reference facts into skills: the KQL and Defender XDR cheatsheets, the Kusto best practices and
  join reference, the advanced hunting schema, practices and limits, nine Sentinel pages, the
  declarative agent 1.8 schema text and the raw workflow definition schema.
- The vendored declarative agent 1.8 schema.
- From the [security-copilot-agents](https://github.com/libre-devops/security-copilot-agents)
  repository: `sentinel-incident-triage` and `soc-analyst-sop` are replaced by `detection-triage`;
  `phishing-url-triage` is retired, because Microsoft's Triage Agent covers it;
  `response-orchestrator` and `soar-servicenow-bridge` are not in 1.0.0, because they write (a
  later `ticket-bridge`).

### Verified offline

- Every package against Microsoft's published schemas (declarative agent 1.9, app manifest 1.31,
  plugin 2.4) and the Security Copilot manifest rules.
- Store policy 1140.9 text rules, skill limits, icon sizes, licence tiers.
- Every KQL skill and dataset adapter case in the Kusto emulator.
- Every skill script's tests.
- A rebrand of the repository still builds.

### Not verified

- Upload to a tenant, and Microsoft's responsible AI validation on upload.
- Which capabilities, plugins and tools the model selects at run time, and its answers.
- SCUs per Security Copilot run.
- Behaviour on a real tenant's tables, beyond the canonical columns.

## [0.4.1] - 2026-08-24

Microsoft 365 declarative agents only: `terraform-author`, `logic-app-author`,
`sentinel-rule-author`, `kql-hunt-author`, `agent-author`, `mde-exclusion-reviewer`,
`powershell-author` and `azure-infra-consultant`, with profiles, knowledge packs and the drift gate.
