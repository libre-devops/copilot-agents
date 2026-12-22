# Testing

There is no tenant in CI, so the gate proves what can be proven offline and says what cannot.

## The gate

| Command | What it checks |
|---|---|
| `uv run just validate` | `render --check` (the committed `rendered/` equals a fresh render, both platforms), then `lint` |
| `uv run just test` | pytest for the tools (`tests/`) and every skill's scripts (`m365/skills/*/tests/`), no network |
| `uv run just sca-test` | Every Security Copilot KQL skill case and dataset adapter case in the Kusto emulator |
| `uv run just rebrand-check` | Rebrands a scratch copy with fixed values, then renders, lints and renders the Security Copilot test mode. The rebrand refuses to change how the `ldo` CLI is installed or run |
| `uv run just actionlint` | The workflows, with a pinned actionlint release checked by sha256 |
| `uv run just secret-scan` | The git history, with a pinned gitleaks release checked by sha256 |

CI runs all of them, plus zizmor on the workflows, packaging of the `default`,
`azure-soc-accelerator` and `example` profiles, and `ldo copilot validate --store` on the packages of
every store-mode profile (`just store-profiles`). The org-mode `example` is rendered, linted and
packaged, but the store rules do not apply to it. Two advisory
jobs warn when Microsoft's published schemas or the upstream knowledge documents change.

### Secret scan

gitleaks runs its default rules with two exceptions, and both stay narrow:

- `.gitleaks.toml` allows one regex: the base64 of `not-a-key`, the fake secret in the skill test
  fixtures.
- `.gitleaksignore` lists fingerprints (commit, file, rule, line) of false positives already
  published, such as sha256 values in `rendered/m365/inventory.json` flagged as `generic-api-key`.

Never widen either: no new regex, path or rule allowlist. A real finding is a leaked secret: rotate
it first. A false positive gets its own fingerprint once its commit is final, since the fingerprint
names the commit. Any change to `azapi-provider.txt` or `azapi-resource.txt` changes their hashes in
the inventory and needs new fingerprints.

### When `just` cannot run a recipe

Recipes that start with `#!/usr/bin/env bash` are written to the system temp folder and run from
there. If that folder is mounted `noexec`, they fail with "Permission denied (os error 13)". Point
`just` at a folder in the checkout instead:

```bash
mkdir -p .cache/just
JUST_TEMPDIR="$PWD/.cache/just" uv run just secret-scan
```

The justfile does not `set tempdir`, because `just` refuses to run when that folder does not exist,
which is every fresh clone and every CI run.

## What lint checks

Microsoft 365, for every rendered agent:

- The declarative agent, app manifest and any API plugin against the vendored schema for the
  version each declares, as Draft 7 (see [platform-notes.md](platform-notes.md)).
- Instructions present and within 8,000 characters; no em or en dashes.
- Store policy 1140.9: none of the listed instructional phrases, URLs, emoji or hidden characters in
  names, descriptions, instructions and starters; at least three starters, each `depends_on`
  naming a capability the agent declares. Other forms of the
  listed verbs are warnings.
- One name: the app manifest short name, the declarative agent name and any plugin's
  `name_for_human` are identical, and at most 30 characters.
- The licence tier the edition allows: Premium declares `licence`, Basic declares what its
  capabilities need. No skills in a Basic agent.
- The profile's build mode ([editions.md](editions.md)). Store: every scope node of `Email`,
  `TeamsMessages`, `Meetings`, `OneDriveAndSharePoint` and `GraphConnectors` empty, and no
  `Dataverse`, `EmbeddedKnowledge`, `ScenarioModels` or `sensitivity_label`. Org: at most 5 Teams
  URLs, 25 group mailboxes and 5 meetings.
- Skills: front matter, name equal to the folder, the description's version, scripts only in
  `scripts/`, file types, folder depth, file and skill counts, no `tests/` or `extract/` packaged,
  and each skill's licence record (`references/sources.md` and a `license` naming its data
  licences; warnings for now).
- Icons: colour 192 by 192, outline 32 by 32 with transparency.
- For a profile other than the default, any default branding value that leaked into the output.

Security Copilot: the manifest schema and its semantics (inputs, settings, skill references,
targets), read-only skills, `max_items` on every fetch, no hardcoded time windows, the guardrail
wording, names, and the SOP library. Store text rules are warnings on this platform. Each promptbook:
its schema, every input declared and used, the guardrail in the first prompt, and a guide equal to a
fresh render.

## The Kusto emulator

`just sca-test` starts the Kusto emulator (Kustainer) in Podman or Docker, or reuses one already
answering on `SCA_KUSTO_PORT` (default 8080). It renders in test mode, where every
`{{dataset:X}}` becomes a plain table `X` with the canonical columns, then hands each agent's queries
and cases to `ldo copilot test`, which creates the tables, ingests each case's rows, runs the query
with the case's inputs and compares the result. The `ldo` command comes from PyPI at a pinned
version (`LDO` overrides it). Stop the emulator when you finish
(`podman rm -f copilot-agents-kusto`).

## What this proves

- Every package is well formed against Microsoft's published schemas and the store text rules.
- Every limit is respected.
- Every KQL skill and adapter returns what its cases say, on the emulator's engine.
- Every skill script does what its tests say.
- A fork can rebrand and still build.
- The release assets are the ones CI built (SHA256SUMS, SBOM, attestations).

## What it does not prove

- **That an upload is accepted.** Microsoft's portals run their own validation, including
  responsible AI checks, which no offline tool reproduces.
- **How the model behaves.** Answers, tool selection and refusals depend on the model, which
  Microsoft changes. Each agent ships behaviour cases (`evals/` for Security Copilot, starters and
  the build guide's checks for Microsoft 365) to run in a tenant.
- **What a run costs.** SCUs per Security Copilot run are only visible in the usage dashboard.
- **That real tables match.** The emulator runs against the canonical columns and the adapter
  cases' rows. A tenant whose tables differ (a missing column, a licence-gated product) shows up only
  in that tenant, where the agents report it as "not assessed".
- **Licence behaviour.** Which users can open an agent is set by the tenant's licences and policies.
