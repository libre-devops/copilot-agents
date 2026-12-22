<div align="center">
  <a href="https://libredevops.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://libredevops.org/assets/libre-devops-white.png">
      <img alt="Libre DevOps" src="https://libredevops.org/assets/libre-devops-black.png" width="300">
    </picture>
  </a>
</div>

# Copilot Agents

Microsoft 365 Copilot and Microsoft Security Copilot agents as code, for any organisation.

[![CI](https://github.com/libre-devops/copilot-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/libre-devops/copilot-agents/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/libre-devops/copilot-agents?sort=semver&label=release)](https://github.com/libre-devops/copilot-agents/releases/latest)
[![License](https://img.shields.io/github/license/libre-devops/copilot-agents)](./LICENSE)

---

## Overview

Agents for two Microsoft platforms, built from one repository:

- **Microsoft 365 Copilot**: declarative agents for engineers and security staff, in two
  editions. Premium, the main line, is for users with a Microsoft 365 Copilot licence; Basic is for
  Copilot Chat without one.
- **Microsoft Security Copilot**: read-only SOC agents (triage, shift handover, detection tuning,
  identity hygiene, hunting) that run on Defender and Sentinel data and spend Security Compute
  Units (SCUs).

Every agent is source: instruction fragments, skills, logical datasets and KQL tests. A **profile**
supplies the organisation's names, publisher, app ids and data mapping, so the same agents build
for any organisation without editing a fragment. The toolchain renders the profile, checks the
result offline against Microsoft's published schemas and the store text rules, runs every KQL case
in the Kusto emulator, and packages what you upload.

Use it when you want agents you can review, version and rebuild, rather than ones typed into a
portal form. Nothing here needs a tenant until you install.

## The agents

Security Copilot. All read only, every schedule off until you set one.

| Agent | Kind | What it does |
|---|---|---|
| `detection-triage` | triggered and interactive | Triages alerts from your own detections (custom detections and Sentinel analytics rules), with evidence and the SOP steps that apply |
| `shift-handover` | triggered | Open incidents by severity and age, what changed, what agents handled, what needs a decision |
| `detection-tuning` | triggered | Ranks rules by wasted analyst time and drafts each tuning change for review |
| `identity-hygiene` | triggered | Identities needing a decision: stale accounts and guests, privileged roles, break-glass use |
| `threat-hunting` | interactive | Hunts from a tested pack, enriches indicators, proposes the next pivot or a rule |

Security Copilot promptbooks: prompts an analyst runs in order, as guides to paste into the portal.

| Promptbook | What it does |
|---|---|
| `incident-first-look` | Who has an incident, what is in it, what to check next, and a ticket note |
| `account-compromise-check` | One account's sign-ins, the changes after them, and a verdict |
| `phishing-report-check` | Whether a reported email was delivered, who else got it and who clicked |

## Choose an edition

| Edition | For | Licence | Agents |
|---|---|---|---|
| **Premium** | the main line: skills, scripts and, next, your own SharePoint, connectors and mail | a Microsoft 365 Copilot licence for every user | all 13 below |
| **Basic** | Copilot Chat users without a licence | none, or pay-as-you-go metering | none yet |

Both editions share fragments, skills and knowledge; the folder an agent lives in decides its
edition and the rules it is checked against. See [docs/editions.md](./docs/editions.md).

Microsoft 365 Copilot, Premium edition.

| Agent | Skills | What it does |
|---|---|---|
| `security-helper` | yes | Answers staff security questions from your policies, checks a suspicious message |
| `incident-explainer` | yes | Turns a triage note into briefs for managers, staff and executives, with notification deadlines |
| `audit-evidence` | yes | Lists the evidence each control needs and how to collect it |
| `detection-rule-author` | yes | Writes and reviews Sentinel and Defender detection rules with test cases |
| `kql-hunt-author` | yes | Writes and reviews hunting KQL for Defender and Sentinel |
| `agent-reviewer` | yes | Reviews agent manifests for data reach, write actions and missing injection rules |
| `graph-permissions-advisor` | yes | Least privileged Microsoft Graph permissions for an app, and reviews what one asks for |
| `azure-custom-role-author` | yes | Writes and reviews least privilege Azure custom roles, preferring a built-in role |
| `terraform-author` | yes | Terraform to the Libre DevOps Terraform Standard |
| `logic-app-author` | yes | Logic App Standard workflow definitions |
| `azure-infra-consultant` | yes | Azure design and review to the house standards |
| `powershell-author` | yes | PowerShell 7 to the house style |
| `mde-exclusion-reviewer` | yes | Reviews Defender for Endpoint exclusions against the never-exclude lists |

Each agent's folder has a README with its licence tier, what it reads and its limits.

## Prerequisites

[`uv`](https://docs.astral.sh/uv/). It brings Python and the task runner. The KQL tests also need
Podman or Docker for the Kusto emulator.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Linux and macOS. On Windows, use WSL: the recipes run in `sh`. `just actionlint` and
`just secret-scan` fetch Linux x86_64 releases; on macOS install actionlint and gitleaks with brew.

## Quick start

```bash
git clone https://github.com/libre-devops/copilot-agents.git
cd copilot-agents
uv sync
uv run just quickstart              # render, lint and show the first build guide
uv run just package                 # dist/default/
```

Under your own name:

```bash
uv run just new-profile acme        # asks for each value, with defaults
uv run just package acme            # dist/acme/
uv run just sca-package acme        # the Security Copilot half only
```

`profiles/acme.yaml` is gitignored, so an internal profile cannot reach a public repository by
accident. See [docs/profiles.md](./docs/profiles.md).

| Output | Default profile | Any other profile |
|---|---|---|
| Rendered agents | `rendered/m365/<edition>/`, `rendered/security-copilot/` (committed) | `build/<profile>/` |
| Packages | `dist/default/` | `dist/<profile>/` |

`dist/<profile>/` holds `m365/<edition>/<agent>-<version>.zip` (app packages, `premium` or `basic`),
`m365/skills/<skill>-<X.Y>.zip`
(one per skill, for Agent Builder), `security-copilot/<agent>-<version>.yaml` and `-store.zip`,
`security-copilot/promptbooks/<promptbook>-<version>.md`, and `SHA256SUMS` over all of them.

## Install

**Microsoft 365 Copilot**, two routes:

| | Agent Builder | App package |
|---|---|---|
| Who | any user | a Teams or Microsoft 365 admin |
| How | paste from `rendered/m365/<edition>/<agent>/BUILD-GUIDE.md`, upload each skill zip | upload `dist/<profile>/m365/<edition>/<agent>-<version>.zip` in the admin centre, Integrated apps |
| Shared by | a link, or the Agent Store | assignment to users and groups |
| Best for | trying an agent, sharing with a team | rolling out to an organisation |

Agent Builder is a form with no import, so every render writes a build guide that gives the value
for each field in order. Skills are uploaded one zip per skill, with `SKILL.md` at the zip root.

**Security Copilot**: upload `dist/<profile>/security-copilot/<agent>-<version>.yaml` on the
Security Copilot **Build** page, test it at user scope, then an Owner publishes it to the workspace.
Each agent runs as a user account you choose at setup. See
[docs/security-copilot.md](./docs/security-copilot.md) for the routes, the identity and the SCU cost.

Every route is a portal or admin step: nothing here signs in to your tenant.

## Testing

`uv run just validate` is the offline gate CI runs: the drift check (`rendered/` must equal a fresh
render) then lint. `uv run just test` runs pytest for the tools and every skill's scripts, and
`uv run just sca-test` runs every KQL case in the Kusto emulator. See
[docs/testing.md](./docs/testing.md) for what the gate proves and what only a tenant can.

## Limits

- The gate proves an agent is well formed. It cannot prove how the model behaves, what a Security
  Copilot run costs, or that an upload is accepted: each agent ships test cases to run in your own
  tenant.
- Premium agents are for licensed users. Basic agents use only what Copilot Chat users get without
  a licence (web search, code interpreter, image generation), or metering where a tenant has it
  on, and have no skills yet. Each agent README states its tier.
- Security Copilot runs spend SCUs from your capacity. Schedules ship off and each fetch returns at
  most `max_items` items (default 5). Microsoft Perception is billed separately, per outcome.
- Security Copilot custom agents run as an existing user account chosen at setup, with its access
  and permissions. A dedicated agent identity is offered only for Microsoft-built agents.
- Both platforms change often. Dated findings are in
  [docs/platform-notes.md](./docs/platform-notes.md).

## Documentation

| Doc | What it covers |
|---|---|
| [docs/editions.md](./docs/editions.md) | Premium and Basic: who each is for and the rules each is checked against |
| [docs/authoring.md](./docs/authoring.md) | Writing and changing agents on both platforms |
| [docs/profiles.md](./docs/profiles.md) | Profiles: branding, app ids, Security Copilot names, datasets and lists |
| [docs/datasets.md](./docs/datasets.md) | Logical datasets, adapters and how to map your own tables |
| [docs/testing.md](./docs/testing.md) | The gate, the emulator, what is and is not proven |
| [docs/security-copilot.md](./docs/security-copilot.md) | Upload routes, updates, promptbooks, identity, SCU cost, ISOC, cases and Perception |
| [docs/knowledge.md](./docs/knowledge.md) | Knowledge files for the Microsoft 365 agents |
| [docs/instruction-budget.md](./docs/instruction-budget.md) | The 8,000 character instruction cap |
| [docs/releasing.md](./docs/releasing.md) | Cutting a release and verifying one |
| [docs/platform-notes.md](./docs/platform-notes.md) | Dated platform facts and where Microsoft disagrees with itself |

## Forking

`uv run just rebrand` rewrites the repository for a fork: names, URLs, the app id namespace and the
Security Copilot names. Dependencies keep their names: the `ldo` CLI from `libre-devops-helpers`,
its `--ldo` flag and its `LDO` override. Run it once, just after you fork, before anything is
installed. CI runs it on a scratch copy and then the gate, so a rebrand always builds.

## Privacy

Nothing here calls a Libre DevOps service or collects data. The Microsoft 365 agents run in your
tenant under
[Microsoft's data, privacy and security terms for Microsoft 365 Copilot](https://learn.microsoft.com/en-us/copilot/microsoft-365/microsoft-365-copilot-privacy).
The Security Copilot agents read your Defender and Sentinel data as the user account you assign,
under [Microsoft's Security Copilot privacy and data security terms](https://learn.microsoft.com/en-us/copilot/security/privacy-data-security).
What any agent can reach is set by the capabilities, plugins and identity you choose.

The `developer.privacyUrl` and `developer.termsOfUseUrl` fields in each app manifest point here and
at the licence.

## Licence

The code, fragments, profiles and agent definitions are [MIT](./LICENSE). Data and documents that
came from elsewhere keep their own licences:

- Knowledge files: [m365/knowledge/ATTRIBUTION.md](./m365/knowledge/ATTRIBUTION.md), and each
  file's header (MIT, CC BY 4.0, MPL 2.0).
- Skill reference data: each skill's `references/sources.md`, and the `license` field in its
  `SKILL.md`.
- Microsoft schemas in `schema/microsoft/`: Microsoft's, byte for byte, with no licence statement
  of their own (see its README).

Learn text ships only where its public source repository grants a licence (CC BY 4.0, listed in
`ATTRIBUTION.md`): Learn's own terms are for personal, non-commercial use. The rule for skills is
that data from a Learn page without such a licence is kept as facts in our own words, with a link.
