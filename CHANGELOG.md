# Changelog

All notable changes to this repository. Versions follow [Semantic Versioning](https://semver.org/).
A release tag `vX.Y.Z` must match a dated section here and the version in `pyproject.toml`; the
release workflow checks both.

## [1.0.0] - Unreleased

The first release with both platforms: Microsoft 365 Copilot and Microsoft Security Copilot agents
from one repository and one profile.

### Added

- Security Copilot agents: `detection-triage`, `shift-handover`, `detection-tuning`,
  `identity-hygiene`, `threat-hunting`. All read only, every schedule off by default.
- Microsoft 365 agents: `security-helper`, `incident-explainer`, `audit-evidence`, with skills.
- Agent Skills for Microsoft 365 agents (`m365/skills/`), packaged in each app package and as one
  Agent Builder zip per skill.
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

- Declarative agent 1.9 (was 1.8) and app manifest 1.31 (was 1.18, which has no schema). Every
  rendered file is validated against Microsoft's published schema as Draft 7.
- Store policy 1140.9 text rules are lint errors for Microsoft 365 agents.
- Each Microsoft 365 agent declares its licence tier, checked against its capabilities.
- `detection-rule-author` replaces `sentinel-rule-author` and `agent-reviewer` replaces
  `agent-author`, keeping their app ids so installed copies update in place.
- `kql-hunt-author` and the five carried-over agents (`terraform-author`, `logic-app-author`,
  `azure-infra-consultant`, `powershell-author`, `mde-exclusion-reviewer`) pass the new gate.
- Packages moved from `dist/` to `dist/<profile>/`; `just package` replaces `render --package`.
- `just rebrand` covers the Security Copilot names and takes every value as a flag.

### Removed

- The vendored declarative agent 1.8 schema.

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
