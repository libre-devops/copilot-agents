# Editions

The Microsoft 365 agents come in two editions. The folder an agent lives in is its edition: there is
no field to set.

| Edition | Folder | For | Declared tier |
|---|---|---|---|
| **Premium** | `m365/premium/agents/<id>/` | Users with a Microsoft 365 Copilot licence. The main line | `licence` |
| **Basic** | `m365/basic/agents/<id>/` | Copilot Chat users without a licence | `none`, or `payg` with metering |

Fragments, skills and knowledge are shared: `m365/fragments/`, `m365/skills/` and `m365/knowledge/`.

## Licence tiers

Each capability sits in a row of Microsoft's
[licensing table](https://learn.microsoft.com/en-us/plugins/prerequisites):

| Tier | Who can use it | Capabilities |
|---|---|---|
| `none` | Copilot Chat users with no licence and no metering | `WebSearch`, `CodeInterpreter`, `GraphicArt` |
| `payg` | Pay-as-you-go metering or a Microsoft 365 Copilot licence | `OneDriveAndSharePoint`, `GraphConnectors`, `Dataverse`, `EmbeddedKnowledge` |
| `licence` | A Microsoft 365 Copilot licence | `Email`, `People`, `TeamsMessages`, `Meetings` |

An agent needs the highest tier of its capabilities. A capability the table does not list is
treated as `licence`.

## The rules

| Rule | Premium | Basic |
|---|---|---|
| Declared `licence_tier` | `licence`, always | `none` or `payg`, equal to what the capabilities need |
| Capabilities need less than declared | INFO: "uses no Premium-only feature" | error |
| Skills | allowed, up to 8 | error, until it is confirmed that unlicensed users get them |

The linter enforces the tier rules and the renderer refuses skills in a Basic agent.

Rules for both editions:

- An id is unique across editions, because it names the rendered folder, the package and the
  derived app id. A Basic counterpart of a Premium agent is `<id>-basic`.
- Moving an agent between editions keeps its app id: the id is derived from the agent id, not the
  folder. A copy under a new id is a new app.
- One name: the agent `name` is also the app manifest short name, so it is at most 30 characters
  after `{{brand_short}}` is substituted. The app manifest full name is `package.full_name`.

## Store package or your own catalogue

The profile's `m365.mode` decides what a package may carry. It applies to both editions.

| | `store` | `org` |
|---|---|---|
| For | One package for many organisations: Microsoft's store, or any tenant | One organisation's own catalogue (line of business) |
| Profiles | `default`, `azure-soc-accelerator` | `example`; `just new-profile` offers it first |
| Scope nodes | Always empty: each agent reads all the work data its user can reach | Filled from `m365.scopes`; an empty list leaves the node empty |
| `Dataverse`, `EmbeddedKnowledge`, `ScenarioModels`, `sensitivity_label` | Lint error | Allowed |
| `m365.embed_knowledge` | Refused | Knowledge files go in the package as `EmbeddedKnowledge` |
| `ldo copilot validate --store` in CI | Yes | No |

Both rules are Must fix in the
[Copilot agent validation guidelines](https://learn.microsoft.com/en-us/microsoftteams/platform/concepts/deploy-and-publish/appsource/prepare/review-copilot-validation-guidelines):
a multi-tenant agent leaves the nodes of `Email`, `TeamsMessages`, `Meetings`,
`OneDriveAndSharePoint` and `GraphConnectors` empty, and the four features above are line of
business only.

### Scopes

Tenant values never go in an agent. A capability names a purpose, and the profile maps the purpose
to a list:

```yaml
# agent.yaml
capabilities:
  - name: OneDriveAndSharePoint
    scope: sharepoint.security_policies
  - name: Email
    scope: mailboxes.security_reports
  - name: People
    include_related_content: true

# profile
m365:
  mode: org
  scopes:
    sharepoint:
      security_policies: [https://example.sharepoint.com/sites/SecurityPolicies]
    mailboxes:
      security_reports: [phishing-reports@example.com]
```

| Kind | Capability | Fills | Limit |
|---|---|---|---|
| `sharepoint` | `OneDriveAndSharePoint` | `items_by_url[].url` | none |
| `connectors` | `GraphConnectors` | `connections[].connection_id` | none |
| `teams` | `TeamsMessages` | `urls[].url` | 5 |
| `mailboxes` | `Email` | `group_mailboxes` | 25 |

The purposes are listed once, in [schema/profile.schema.json](../schema/profile.schema.json). The
renderer fails a `scope` whose kind does not match the capability or whose purpose is not there;
add a purpose to the schema first. Other options an agent may carry: `sites` on `WebSearch`,
`include_related_content` on `People`, and `folders` on `Email`. `folders` narrows the mailbox, so
it is a scope node too: applied in org mode, left out in store mode. `Meetings` has no scope kind:
its `items_by_id` are single meetings, at most 5.

A profile's `agent_overrides` may still give literal nodes. They are the publisher's own, so they
pass through, and the linter fails them in store mode.

### Embedded knowledge

`m365.embed_knowledge: true` (org mode only) puts each agent's `knowledge_files` in its package as
`EmbeddedKnowledge`, next to the manifest: at most 10 files of 1 MB each, `.doc`, `.docx`, `.ppt`,
`.pptx`, `.xls`, `.xlsx`, `.txt` or `.pdf`. The 1.9 reference still says embedded files are not
enabled, so the shipped profiles leave it off. See [platform-notes.md](platform-notes.md).

## Output

| | Premium | Basic |
|---|---|---|
| Rendered (default profile) | `rendered/m365/premium/<id>/` | `rendered/m365/basic/<id>/` |
| Rendered (other profiles) | `build/<profile>/m365/premium/<id>/` | `build/<profile>/m365/basic/<id>/` |
| App packages | `dist/<profile>/m365/premium/<id>-<version>.zip` | `dist/<profile>/m365/basic/<id>-<version>.zip` |

Skill zips stay in `dist/<profile>/m365/skills/`. `rendered/m365/inventory.json` records the build
mode, and each agent's edition, the tier it declares and the tier its capabilities need. Each build guide states
the edition and tier.

## Adding an agent to an edition

1. Create `m365/<edition>/agents/<id>/agent.yaml` and a `README.md` with a `## Licence tier` section.
2. Declare `licence_tier` for the edition.
3. `uv run just render`, then `uv run just validate`.

See [authoring.md](authoring.md) for the agent definition.
