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

## Output

| | Premium | Basic |
|---|---|---|
| Rendered (default profile) | `rendered/m365/premium/<id>/` | `rendered/m365/basic/<id>/` |
| Rendered (other profiles) | `build/<profile>/m365/premium/<id>/` | `build/<profile>/m365/basic/<id>/` |
| App packages | `dist/<profile>/m365/premium/<id>-<version>.zip` | `dist/<profile>/m365/basic/<id>-<version>.zip` |

Skill zips stay in `dist/<profile>/m365/skills/`. `rendered/m365/inventory.json` records each
agent's edition, the tier it declares and the tier its capabilities need. Each build guide states
the edition and tier.

## Adding an agent to an edition

1. Create `m365/<edition>/agents/<id>/agent.yaml` and a `README.md` with a `## Licence tier` section.
2. Declare `licence_tier` for the edition.
3. `uv run just render`, then `uv run just validate`.

See [authoring.md](authoring.md) for the agent definition.
