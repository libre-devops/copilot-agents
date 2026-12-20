# LDO Logic App Author

Writes, repairs and reviews Azure Logic App workflow definitions in Workflow Definition Language,
to the [Libre DevOps Azure Logic App Standard](https://libredevops.org/docs/documents/azure-logic-app-standards/).

> **Not yet run live.** Nothing here has been run in a Microsoft 365 tenant, and the skill
> scripts have not run in Copilot's sandbox. They pass their tests locally (`just test`); treat
> the agent as untested until you have tried it in your own tenant.

## Why this agent exists

WDL punishes guessing. Most mistakes are accepted at save time and fail later, at deploy or silently
at run time. The instructions encode the failures that have actually cost time on a live estate:

- A `runAfter` catch marks the failure handled, so **the run reports Succeeded**. Pair it with a
  `Terminate` or the failure is invisible.
- `Until` is do-until: the body always runs at least once, so a fallback inside it fires on exactly
  the quiet case the loop was meant to skip.
- Variables changed under a parallel `Foreach` give unpredictable results: set its concurrency
  to 1.
- `union()` on arrays de-duplicates, so paging with it silently drops legitimate repeats.
- An `ApiConnection` POST with no `body` creates an empty record that saves cleanly.
- `Compose` output lives only in run history, which expires and is not queryable.
- Action names are stored keys: the designer shows `SNOW - Find ticket`, references use
  `SNOW_-_Find_ticket`, and nothing validates the link at save time.

It also identifies which of the three export wrappers it was handed (bare definition, portal code
view, ARM resource GET) and returns the same shape.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities are
also metered for unlicensed users with pay-as-you-go billing, though Microsoft's pages disagree for
SharePoint; this edition is built for licensed users.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.engineering_standards` | The organisation's own Logic App standards |
| `GraphConnectors` | `connectors.code_repositories` | Existing workflows and playbooks, found and checked |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. The organisation's own standards outrank the house
ones, and the answer cites them. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `logic-app-workflow-check` | Wrapper, `runAfter` graph, loops and limits, variables, expression functions, parameters, plain-text secrets, connections |

The data comes from the Logic Apps documentation (CC BY 4.0), the annotated workflow schema in the
Libre DevOps Logic App module (MIT) and the house standard (MIT). The skill's `extract/` folder
rebuilds it.

## Knowledge

Seven uploaded documents, which is what makes it authoritative rather than merely fluent:

| File | What it is |
|---|---|
| `azure-logic-app-standards.txt` | the Libre DevOps Azure Logic App Standard |
| `logic-app-workflow-definition-schema.txt` | the 2016-06-01 workflow definition JSON schema |
| `wdl-schema-reference.txt` | Microsoft's Workflow Definition Language schema reference |
| `wdl-triggers-and-actions.txt` | every trigger and action type, with its inputs |
| `wdl-expression-functions.txt` | the full WDL expression function list |
| `azapi-provider.txt` | the Terraform AzApi provider overview |
| `azapi-resource.txt` | the `azapi_resource` reference |

AzApi is there because a workflow deployed through `azapi_resource` is a different shape from the
`azurerm` one, and the agent has to know which it is writing.

Plus `WebSearch`, scoped to the Libre DevOps standards and Microsoft Learn's Azure and connector
documentation, for anything the files do not cover.

In your own catalogue, an org-mode profile with `m365.embed_knowledge: true` ships these files in
the package as `EmbeddedKnowledge`. It is off in every shipped profile, because Microsoft's 1.9
reference still states embedded files are not enabled yet.

See [docs/knowledge.md](../../../../docs/knowledge.md) and
[docs/platform-notes.md](../../../../docs/platform-notes.md).

## What it will not do

It does not deploy or validate anything. Its skill checks the text of a definition; validation
is a deploy-time ARM operation, so the agent tells you to run `az deployment group validate` or
`terraform plan`.

## Install

Two routes, both described in the [repository README](../../../../README.md#install): paste
`rendered/m365/premium/logic-app-author/BUILD-GUIDE.md` into Agent Builder, or have an admin upload
`dist/default/m365/premium/logic-app-author-1.0.0.zip`, built with `just package`.
