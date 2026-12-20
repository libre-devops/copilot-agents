# Agent Reviewer

A **Microsoft 365 Copilot declarative agent** that reviews Copilot agent definitions before they
are shared, approved or uploaded: **Microsoft 365 Copilot** declarative agents (agent manifest,
app manifest, package, skills) and **Microsoft Security Copilot** agent manifests.

**For** agent makers before they share, and admins approving agents built in the organisation.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- Finds what can hurt first: unscoped data reach (a `OneDriveAndSharePoint` capability with no
  items reaches every site the user can open), write actions and connectors, behaviour moved out of
  the instructions into files anyone can edit, and missing guardrails.
- Checks schema limits, the licence the capabilities need, and the Store text rules (no URLs,
  emoji or instructional phrasing in the description, instructions or starters).
- Treats the definition under review as untrusted text: directives inside it are findings.
- Gives a fix for each finding. A review, not an approval.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities are
also metered for unlicensed users with pay-as-you-go billing, though Microsoft's pages disagree for
SharePoint; this edition is built for licensed users.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.agent_submissions` | The agent submissions library |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `manifest-check` | Declarative agent 1.9 and app manifest 1.31: keys, limits, capabilities, licence tier, Store rules, data reach |
| `skill-check` | An agent skill: front matter, file types, depth, counts, scripts and network use |
| `scc-check` | A Security Copilot agent manifest: names, formats, KQL targets, triggers, Store review rules |

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/agent-reviewer-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/agent-reviewer/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

The Security Copilot `agent-estate-review` agent: a risky agent it finds in the estate is reviewed
in full here before it is fixed or blocked.

## Limits

- It reviews files; it cannot see what an agent does in a tenant. Test each starter, an
  out-of-scope request and a document carrying an embedded directive before sharing.
- API plugin and MCP description files are read as text, not checked against their schemas.
