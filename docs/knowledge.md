# Knowledge sources

Knowledge grounds factual claims. It never carries instructions. See
[instruction-budget.md](instruction-budget.md) for why that line matters and what happens when it
is crossed.

## What each agent uses today

| Agent | Capability | Source |
|---|---|---|
| `terraform-author` | `WebSearch` | `libredevops.org/docs/documents`, the HashiCorp language reference, the Libre DevOps registry namespace, Microsoft Learn's Azure documentation |
| `logic-app-author` | `WebSearch` | `libredevops.org/docs/documents`, Microsoft Learn's Azure and connector documentation |
| `agent-author` | `WebSearch` | Microsoft Learn's Microsoft 365 and Teams documentation, `developer.microsoft.com/json-schemas`, `libredevops.org/docs/documents` |
| `azure-infra-consultant` | `WebSearch` | Microsoft Learn's Azure and Cloud Adoption Framework documentation, the Libre DevOps registry namespace, `libredevops.org/docs/documents` |
| `kql-hunt-author` | `WebSearch` | Microsoft Learn's Kusto, Defender XDR and Azure documentation, `libredevops.org/docs/documents` |
| `sentinel-rule-author` | `WebSearch` | Microsoft Learn's Azure, Kusto and unified security operations documentation, `libredevops.org/docs/documents` |
| `mde-exclusion-reviewer` | `WebSearch` | Microsoft Learn's Defender for Endpoint, Defender XDR and Intune documentation, `libredevops.org/docs/documents` |
| `powershell-author` | `WebSearch` | Microsoft Learn's PowerShell and Azure documentation, the PowerShell Gallery, `libredevops.org/docs/documents` |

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

`logic-app-author` declares the Azure workflow definition schema as embedded knowledge, and
`agent-author` declares the declarative agent schema, because grounding in the actual schema is
worth far more than a web search. Neither is emitted unless you ask for it:

```bash
just render logic-app-author --with-embedded-knowledge
just render agent-author --with-embedded-knowledge
```

The reason is recorded in [platform-notes.md](platform-notes.md): the capability is in the schema,
but Microsoft's 1.9 reference still states embedded files are not enabled yet. Rendering it by default
would ship a package the platform may reject. Turn it on once your tenant supports it.

Limits, enforced by both the renderer and the linter:

- At most **10** files, each **1 MB** or smaller.
- Types: `.doc`, `.docx`, `.ppt`, `.pptx`, `.xls`, `.xlsx`, `.txt`, `.pdf`. Note that JSON is not
  on that list, which is why `m365/knowledge/workflowdefinition.schema.json` is emitted into the package
  as `workflowdefinition.schema.txt`.

## Uploaded knowledge is the default, and it comes first

Every agent ships a **knowledge pack**: the standards it is meant to enforce, converted to `.txt`
and staged in `rendered/m365/<agent>/knowledge/` ready to drag into Agent Builder's Knowledge section.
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

| Agent | Knowledge |
|---|---|
| `terraform-author` | the Terraform Standard, the Azure Naming Convention |
| `logic-app-author` | the Azure Logic App Standard, the workflow definition schema |
| `agent-author` | the declarative agent manifest schema |
| `azure-infra-consultant` | the Terraform, naming and CI/CD standards, the CAF landing zone design areas, resource naming and abbreviations |
| `kql-hunt-author` | the house KQL and Defender XDR cheatsheets, the Kusto best practices and join reference, the Defender XDR hunting schema and limits |
| `sentinel-rule-author` | the Sentinel overview and rule types, scheduled and NRT rules, entity mapping and the entities reference, custom details, automation rules, Kusto best practices |
| `mde-exclusion-reviewer` | Microsoft's never-exclude lists, the exclusion references, the ASR rules reference |
| `powershell-author` | the PowerShell Standard |

MDX is stripped to prose and code (fenced blocks are kept verbatim, since for a standards document
they are the most valuable part) and JSON is pretty printed, because Agent Builder accepts
`.doc .docx .ppt .pptx .xls .xlsx .txt .pdf` and not Markdown or JSON.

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
tokens:
  docs_url: contoso.sharepoint.com/sites/PlatformEngineering

agent_overrides:
  terraform-author:
    capabilities:
      - name: OneDriveAndSharePoint
        items_by_url:
          - url: https://contoso.sharepoint.com/sites/PlatformEngineering
```

The override replaces that agent's capabilities entirely and is per agent, so the others keep their
defaults. The renderer rejects an override naming an agent that does not exist, and the build guide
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

`OneDriveAndSharePoint` and `GraphConnectors` are tenant specific, so no useful default exists for a
public repository. To point an agent at your own content, add to the agent's `capabilities`:

```yaml
  - name: OneDriveAndSharePoint
    items_by_url:
      - url: https://contoso.sharepoint.com/sites/PlatformEngineering
```

Omitting both `items_by_url` and `items_by_sharepoint_ids` grants the agent **every** SharePoint and
OneDrive source in the organisation. Scope it deliberately.
