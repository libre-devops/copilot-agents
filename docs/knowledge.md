# Knowledge sources

Knowledge grounds factual claims. It never carries instructions. See
[instruction-budget.md](instruction-budget.md) for why that line matters and what happens when it
is crossed.

## What each agent uses today

| Agent | Web search | Knowledge files | Skills |
|---|---|---|---|
| `terraform-author` | your docs site, the HashiCorp language reference, your registry namespace, Microsoft Learn Azure | Terraform Standard, Azure Naming Convention, azapi provider and resource | `terraform-standard-check`, `azure-name-check` |
| `logic-app-author` | your docs site, Microsoft Learn Azure and connectors | Logic App Standard, annotated workflow definition schema, WDL schema, triggers and actions, expression functions, azapi provider and resource | `logic-app-workflow-check` |
| `azure-infra-consultant` | Microsoft Learn Azure and Cloud Adoption Framework, your registry namespace, your docs site | Terraform, naming and CI/CD standards, CAF design areas, resource naming and abbreviations | `azure-region-check`, `azure-name-check` |
| `powershell-author` | Microsoft Learn PowerShell and Azure, the PowerShell Gallery, your docs site | PowerShell Standard | `powershell-script-check` |
| `mde-exclusion-reviewer` | Microsoft Learn Defender for Endpoint, Defender XDR and Intune, your docs site | the never-exclude lists, the exclusion references, the ASR rules reference | `mde-exclusion-check` |
| `kql-hunt-author` | Microsoft Learn Kusto, Defender XDR and Azure, your docs site | none | `kql-column-check`, `hunt-file`, `test-cases` |
| `detection-rule-author` | Microsoft Learn Defender XDR, Azure and Kusto, your docs site | none | `rule-check`, `test-cases`, `kql-column-check` |
| `agent-reviewer` | Microsoft Learn Microsoft 365, Copilot and legal, your docs site | none | `manifest-check`, `skill-check`, `scc-check` |
| `graph-permissions-advisor` | Microsoft Learn Graph, Entra and Exchange, your registry namespace | none | `graph-permission-lookup`, `graph-permission-review`, `graph-permission-render` |
| `azure-custom-role-author` | Microsoft Learn Azure and CLI, the HashiCorp provider registry, your registry namespace | none | `rbac-role-check`, `rbac-builtin-compare`, `rbac-role-render` |
| `audit-evidence` | Microsoft Learn Entra, Purview, Defender XDR and Graph | none | `evidence-plan`, `evidence-index-check` |
| `security-helper` | none | none | `policy-answer`, `message-check`, `label-guide` |
| `incident-explainer` | none | none | `incident-brief`, `stakeholder-messages`, `notification-clock` |

Every agent carries its reference facts in its skills (`references/` in each skill folder), which
travel in the app package, and declares `CodeInterpreter` so the skill scripts can run. The five
engineering agents also upload knowledge files: the standards themselves, which a person adds by
hand. See [authoring.md](authoring.md) for the skills.

`WebSearch` is in the no-licence tier: it works for Copilot Chat users with no Microsoft 365 Copilot
licence and no metering, which makes it the right default for an open source agent that strangers
will install. See [platform-notes.md](platform-notes.md) for the tiers.

## WebSearch constraints, which the renderer enforces

- At most **four** sites per agent.
- Each URL takes **at most two path segments**. `https://contoso.com/projects/mark-8` is valid,
  `https://contoso.com/projects/mark-8/beta-program` is not.
- No query string.

Every agent exposes its `WebSearch` capability through `user_overrides`, so an operator can toggle
it off in the Copilot UI without a new package.

## EmbeddedKnowledge, and why it is off by default

A profile in `org` mode with `m365.embed_knowledge: true` ships each agent's `knowledge_files` in
its package as the `EmbeddedKnowledge` capability, next to the manifest. Every shipped profile
leaves it off.

Two reasons, recorded in [platform-notes.md](platform-notes.md): Microsoft's 1.9 reference still
states embedded files are not enabled, and embedded files are line of business only, so a store
package can never carry them. Turn it on once your tenant supports it.

Limits, enforced by both the renderer and the linter:

- At most **10** files, each **1 MB** or smaller. An agent with more knowledge files fails the
  render: cut the list in an `agent_overrides` entry.
- Types: `.doc`, `.docx`, `.ppt`, `.pptx`, `.xls`, `.xlsx`, `.txt`, `.pdf`.

## Uploaded knowledge is the default, and it comes first

The five engineering agents ship a **knowledge pack**: the standards they are meant to enforce,
converted to `.txt` and staged in `rendered/m365/<edition>/<agent>/knowledge/` ready to drag into Agent
Builder's Knowledge section.
The build guide lists them as step one, before any website.

This is deliberate. Uploaded knowledge is the only grounding route that needs **no connector, no
admin, and no public indexing**, so it works in a locked-down tenant where nothing else does.

The agents are told to use it first. `shared/knowledge-precedence.md` sets the order:

1. **Uploaded knowledge files.** The house standards. Authoritative: they beat web results and they
   beat the model's own training wherever they disagree.
2. **Web search**, only for what the files do not cover, such as provider or connector reference.
3. **The model's own knowledge**, last, only to fill a remaining gap, and it must say when it does.

If a knowledge file should have covered a question and returned nothing, the agent says so instead
of moving on. That turns the silent failure described in the next section into a visible one.

### What ships, and how to refresh it

`m365/knowledge/sources.yaml` declares each document and where it comes from. `just update-knowledge`
fetches, converts and writes them; the result is committed so a render needs no network and the
exact bytes an agent is grounded in show up in a diff.

The table at the top lists which agent uses which file. A file no agent uses is removed, with its
`sources.yaml` entry.

MDX is stripped to prose and code (fenced blocks are kept verbatim, since for a standards document
they are the most valuable part) and JSON is pretty printed, because Agent Builder accepts
`.doc .docx .ppt .pptx .xls .xlsx .txt .pdf` and not Markdown or JSON.

### Licences

Every committed file ships in `rendered/` and in the release bundles, so every source in
`sources.yaml` names its licence, and nothing is committed without one. Each file's header carries
its source, licence, copyright and what was changed, and
[`m365/knowledge/ATTRIBUTION.md`](../m365/knowledge/ATTRIBUTION.md) lists them all. Both are
generated: change `sources.yaml` and run `just update-knowledge`.

| Files | Source | Licence |
|---|---|---|
| Terraform, naming, Logic App, PowerShell and CI/CD standards; the annotated workflow definition schema | Libre DevOps repositories | MIT |
| WDL schema, triggers and actions, expression functions | `MicrosoftDocs/azure-docs` | CC BY 4.0 |
| azapi provider and resource | `Azure/terraform-provider-azapi` | MPL 2.0 |
| Defender exclusion pages, ASR rules reference | `MicrosoftDocs/defender-docs`, frozen | CC BY 4.0, plus the repository's MIT `LICENSE` text |
| CAF design areas, resource naming, abbreviations | `MicrosoftDocs/cloud-adoption-framework`, frozen | CC BY 4.0 |

**Frozen copies.** The Defender and CAF files were fetched on 2026-08-24 from public repositories
that now return 404. The licence those repositories granted then still covers those copies, so they
stay committed exactly as fetched, with a link to the same file in the
[Software Heritage archive](https://archive.softwareheritage.org/). They are never refreshed: the
live pages are on Microsoft Learn, whose
[terms of use](https://learn.microsoft.com/en-us/legal/termsofuse) default to personal,
non-commercial use, so no licence to redistribute them is confirmed.

**Current pages, for your own use.** `just update-knowledge` also saves the current Learn page
behind each frozen copy in `m365/knowledge/local/`, which is gitignored. A profile other than
`default` then ships that page in place of the frozen copy. The default profile's render is
committed, so it always ships the frozen copy. Never commit or publish a file from `local/`.

**A source whose licence is not confirmed.** Mark it `licence: unconfirmed` in `sources.yaml`.
`just update-knowledge` saves it in `m365/knowledge/local/`, never in `m365/knowledge/`, and only a
profile other than `default` ships it. Until it is fetched, the build guide lists it under "Not
shipped" with the command to run.

### Keeping the standards, repointing the modules

The common case is simpler than rebranding: the content is fine, but the Terraform modules it tells
you to use live in your registry rather than the public one. Say where, in your profile:

```yaml
module_sources:
  libre-devops/logic-app-workflow/azurerm: app.terraform.io/acme/logic-app-workflow/azapi
```

```bash
uv run just localise-knowledge
```

Both the `source = "..."` address and its `registry.terraform.io/modules/...` documentation link are
rewritten, because a module on a private registry has no page on the public one. Anything not listed
is left alone. No branding changes unless your profile's tokens differ from the defaults, so this
works perfectly well on an otherwise untouched checkout.

This is the answer when you are happy to use the shipped standards and only the internal specifics
differ: your registry, your module names, your fork of a module.

### When the standards are already yours

If you wrote the Libre DevOps standards and are adopting them internally under another name, you do
not need new documents. Rebrand the shipped ones:

```bash
uv run just localise-knowledge          # uses profiles/default.yaml
uv run just localise-knowledge --profile acme
```

It applies your profile's branding to the prose and writes the result into `m365/knowledge/local/`, which
is gitignored, leaving the upstream packs untouched so `just update-knowledge` still works. It then
prints the `agent_overrides` block to paste.

Two things it will not rewrite, and the reason matters:

- **`libre-devops/<module>/<provider>` Terraform registry sources.** Those modules really are
  published at that address. Renaming them would have the agent recommend a module that does not
  exist, which is worse than leaving the original name visible.
- **The `Source:` provenance line**, so it stays possible to see where a document came from.

`rebrand` leaves `m365/knowledge/*.txt` alone entirely, because rewriting a document you did not write
would falsify it. This is the deliberate exception for when you did.

### Using your own standards

The quickest route is to let the wizard import them:

```bash
uv run just new-profile acme
```

It asks for a path to your Terraform and Logic App standards, accepts a single file or a whole
folder, converts anything Agent Builder will not take (Markdown, YAML, JSON) into `.txt`, skips what
it cannot use, and writes the `agent_overrides` block for you.

**Imported documents land in `m365/knowledge/local/`, which is gitignored.** That is deliberate:
`m365/knowledge/` itself is tracked because the upstream packs are committed there, so an internal
standard dropped in the obvious place would otherwise be committable. Anything under `local/` cannot
be.

By hand, the same thing:

```yaml
agent_overrides:
  terraform-author:
    knowledge_files:
      - local/our-terraform-standard.txt    # from m365/knowledge/local/, gitignored
      - azure-naming-convention.txt         # an upstream pack, from m365/knowledge/
```

A bare name resolves in `m365/knowledge/`, and a `local/` prefix in `m365/knowledge/local/`. You can mix them,
and an agent you do not override keeps its defaults. Files are staged flat into the rendered output,
so the build guide lists them by name.

For a source that is published and Bing-indexable, add its raw URL to `m365/knowledge/sources.yaml` and
run `just update-knowledge` instead, which keeps it refreshable.

Agent Builder allows **20 uploaded files** per agent, and the renderer refuses more.

## Scoped web search cannot see your private documentation

This is the single most important thing to understand before pointing an agent at internal content.

> Web search enables agents to use **the search index in Bing** to respond to user prompts.
>
> Scoped web search relies on content that **Bing indexes** for the configured websites.
>
> [Knowledge sources](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/knowledge-sources), checked 2026-08-23

An intranet, an authenticated SharePoint site, or a private repository is not in Bing's index. If
you point `docs_url` at internal documentation and leave the capability as `WebSearch`, the agent
retrieves **nothing**, and then answers from model knowledge instead. It fails silently: generic
Terraform advice that looks plausible and is not your house standard.

Two related traps:

- **An admin can disable web search tenant wide.** When they do, "agents with web search enabled
  don't report an error and don't include web searches in their knowledge". The debug card still
  claims web search is on.
- **"Only use specified sources" does not fix it.** Agent Builder describes that toggle as
  prioritising your sources, and states plainly that it "doesn't support blocking general AI
  knowledge from your agent's responses". For a hard guarantee you need Copilot Studio.

The instruction fragments mitigate what they can: `shared/grounding.md` tells the agent to report
that a source returned nothing rather than quietly substituting its own knowledge, and to mark
unconfirmed claims `UNVERIFIED`. That is a behavioural mitigation, not a technical one. **The fix is
to give the agent a knowledge source that can actually reach your content.**

## Grounding an agent in private documentation

Knowledge source is a publisher decision, exactly like branding, so a profile can replace an
agent's capabilities:

```yaml
# profiles/acme.yaml
m365:
  mode: org
  scopes:
    sharepoint:
      engineering_standards: [https://contoso.sharepoint.com/sites/PlatformEngineering]

agent_overrides:
  terraform-author:
    capabilities:
      - name: OneDriveAndSharePoint
        scope: sharepoint.engineering_standards
```

The override replaces that agent's capabilities entirely and is per agent, so the others keep their
defaults. Tenant URLs need `org` mode: a store package leaves every scope empty (see
[editions.md](editions.md)). The renderer rejects an override naming an agent that does not exist, and the build guide
changes to tell you to add SharePoint rather than website URLs.

Pick the source that matches where your standards actually live:

| Your standards live in | Capability | Licence | Notes |
|---|---|---|---|
| A SharePoint site or OneDrive | `OneDriveAndSharePoint` | Metering or a Copilot licence | Up to 100 SharePoint files, 50 OneDrive files. Respects each user's own permissions |
| Confluence, Jira, GitHub, ServiceNow, Azure DevOps | `GraphConnectors` | Metering or a Copilot licence | An admin must configure the connector first. Several support scoping by project, space or repository |
| Loose documents you can upload | Uploaded files in Agent Builder | Copilot licence or metered usage | Up to 20 files. **Agent Builder only**: the `EmbeddedKnowledge` manifest capability is not available through the Agents Toolkit path |
| A genuinely public site | `WebSearch` | None | Works for Copilot Chat users with no licence |

Two consequences of permission-respecting sources worth planning for:

- The agent respects **the signed-in user's** permissions. Anyone you share it with who cannot open
  the underlying site gets no grounding from it, and no error explaining why.
- After changing a SharePoint knowledge source, **reshare the agent** so file permissions follow.

## Adding a tenant knowledge source

`OneDriveAndSharePoint` and `GraphConnectors` are tenant specific, so the URLs and connection ids
live in the profile, never in the agent. The agent names a purpose:

```yaml
  - name: OneDriveAndSharePoint
    scope: sharepoint.engineering_standards
```

and an `org`-mode profile lists the sites under `m365.scopes.sharepoint.engineering_standards`. An
empty list, or any `store`-mode profile, leaves the node out, which grants the agent **every**
SharePoint and OneDrive source the user can open. In your own catalogue, scope it deliberately.
