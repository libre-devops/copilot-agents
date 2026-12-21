# Profiles

An agent has two separable halves: what it **does**, and who **publishes and feeds** it. Fragments,
skills and agent definitions own the first. A profile owns the second: names, publisher, app ids,
the Security Copilot names and cost controls, and where each dataset comes from.

That split is what lets you take this repository, point it at your own organisation, and ship the
same agents under your own name without editing a single fragment, and without your
organisation's details ever appearing in a public commit.

## Two kinds of rebranding

| You want | Command | What changes |
|---|---|---|
| The **agents** to carry your brand | `just new-profile <name>` | a profile file, gitignored. Upstream stays intact and `git pull` keeps working |
| The **repository** to be yours | `just rebrand` | README, docs, licence, tracked profiles, agent READMEs, Security Copilot names. A one-off for a fork |

Most people want the first. Use `rebrand` only if you are forking and the Libre DevOps name should
not appear anywhere. It issues a new app id namespace, so run it before anyone builds agents from
your fork: installed agents do not follow an id change.

## Publishing under your own brand

```bash
uv run just new-profile acme     # asks for each value, Enter accepts the default
uv run just package acme         # writes dist/acme/
```

Two commands. `new-profile` asks for the organisation name, the URLs, the colour, the version, the
Security Copilot names and cost controls, the data backend order, a ticket ledger, the Perception
values and whether to read Defender cases, each with a default, so you can hold Enter and still get
a profile that renders, packages and lints.
Placeholder URLs sit on `example.invalid`, which RFC 2606 reserves so it can never resolve: an
unedited value is then obvious in review rather than quietly wrong. Agent Builder does not check
those URLs, so a placeholder is fine there; replace them before publishing an app package.

Add `--defaults` (or use `just new-profile-quick`) to skip the questions entirely. The rendered
agents land in `build/acme/`, the packages in `dist/acme/`, and both are gitignored.

## Your profile will not be committed by accident

`.gitignore` allowlists profiles rather than denylisting them:

```gitignore
profiles/*
!profiles/default.yaml
!profiles/example.yaml
!profiles/azure-soc-accelerator.yaml
!profiles/README.md
```

A profile you create is ignored unless someone deliberately adds an exception. `build/` and `dist/`
are ignored outright, so a rendered internal package cannot be committed either. If you intend to
publish a profile, adding the exception is a conscious act that shows up in review.

## What a profile contains

```yaml
id: acme

# Substituted wherever {{token}} appears, in fragments and in agent definitions alike.
tokens:
  brand_short: ACME          # name prefix, up to 7 characters: "ACME Terraform Author" (30 at most)
  brand_name: Acme Corp      # full organisation name, used in prose
  brand_infix: acm           # lower case product code used inside generated resource names
  registry_url: registry.terraform.io/namespaces/acme
  docs_url: docs.acme.example/standards

publisher:                   # becomes developer{} in the app manifest, all four required
  name: Acme Corp            # 32 characters maximum
  website_url: https://acme.example
  privacy_url: https://acme.example/privacy
  terms_url: https://acme.example/terms

package:
  version: 1.0.0
  accent_color: "#2563EB"    # also the colour of the generated icons

app_id_namespace: <guid>     # ids derive from this, so they are unique per publisher and stable
app_ids: {}                  # optional explicit overrides, keyed by agent id

m365:
  mode: org                  # store: one package for many organisations; org: your own catalogue
  scopes:                    # read in org mode only; agents name a purpose, scope: <kind>.<purpose>
    sharepoint: {security_policies: [https://acme.sharepoint.com/sites/SecurityPolicies]}
    teams: {incident_channels: []}       # empty: the node is left out, so all the user can reach
  embed_knowledge: false     # org mode only: knowledge files in the package as EmbeddedKnowledge

security_copilot:
  descriptor_prefix: Acme    # skillset names are <prefix><AgentName>: letters and digits only
  publisher: Acme Corp       # shown on the agents; Security Store review rejects "Custom"
  product: Security Agents
  cadence_seconds: {}        # trigger period per agent; every schedule ships off
  max_items: 5               # items each fetch returns per run, the first control on SCU cost

backend: [defender, sentinel]   # which adapter answers a dataset that has both

perception:
  agent_tag: Agent           # the tag Microsoft's Triage Agent adds to an incident
triage:
  min_alert_age_minutes: 15  # leave younger alerts to the Triage Agent and the sync

datasets:                    # see datasets.md
  ticket_ledger: null
  detection_catalogue: null
  cases: null
lists:
  perception_triage_titles: {values: []}
  perception_agent_owners: {values: []}   # Perception identities as in Owner and ModifiedBy
  # confidential_incidents: not listed, so empty; see "Confidential incidents" below
```

Every `_url` under `publisher` must be HTTPS and must resolve: they are required fields that store
validation checks. Every profile is validated against
[schema/profile.schema.json](../schema/profile.schema.json), and its `id` must equal the file name.
The renderer refuses a profile that gets any of this wrong. Everything from `security_copilot` down
is optional and takes the defaults shown.

## The three shipped profiles

| Profile | Mode | What it is |
|---|---|---|
| `default` | `store` | Libre DevOps. Standard Microsoft data only; every optional dataset off |
| `example` | `org` | A fictional organisation on Sentinel first, mapping its own ticket table and lists, with made-up scopes |
| `azure-soc-accelerator` | `store` | The default plus the `ticket_ledger` dataset and the `confidential_incidents` list from [azure-soc-accelerator](https://github.com/libre-devops/azure-soc-accelerator)'s `SocIncidents_CL` |

## Store package or your own catalogue

`m365.mode` decides what the Microsoft 365 packages may carry:

- `store` (the default): one package for many organisations. Every scope node is left empty, so
  each agent reads all the work data its user can reach, and no line of business capability
  (`Dataverse`, `EmbeddedKnowledge`, `ScenarioModels`, `sensitivity_label`) is allowed. CI runs
  `ldo copilot validate --store` on these profiles.
- `org`: your own catalogue. Each capability's `scope` is filled from `m365.scopes`, and
  `embed_knowledge` may ship the knowledge files in the package.

`m365.scopes` maps each purpose to a list: SharePoint or OneDrive URLs under `sharepoint`, connection
ids under `connectors`, Teams URLs under `teams` (at most 5), group or shared mailbox addresses under
`mailboxes` (at most 25). An empty list leaves the node out. The purposes are fixed by
[schema/profile.schema.json](../schema/profile.schema.json), so a typo fails the profile. See
[editions.md](editions.md) for the rules and the agent side.

## Security Copilot: names and cost

`descriptor_prefix` names every skillset, so two organisations' agents never collide in one tenant.
`cadence_seconds` turns a trigger on for one agent, for example `shift-handover: 28800` for one run
per eight hour shift. Leave every schedule off until you have measured what a run costs: see
[security-copilot.md](security-copilot.md#scu-cost).

## Microsoft Perception

`perception` and `triage` tell the agents how to recognise work Microsoft's Triage Agent already
did, so they never triage it twice. `lists.perception_triage_titles` holds the alert titles the
Triage Agent covers, copied from Microsoft's Triage Agent page with the date you checked.
`lists.perception_agent_owners` holds the names of your Perception agent identities, as they appear
in an incident's Owner and ModifiedBy. They are lists, not profile values, because KQL needs a
table to test a name against. See
[security-copilot.md](security-copilot.md#isoc-cases-and-microsoft-perception).

## Confidential incidents

`lists.confidential_incidents` holds the ids (the incident's resource name, `IncidentName` in
`SecurityIncident`) of incidents whose details stay with the team that works them, such as Insider
Risk. The shift handover counts them and never names them. Leave it out for an empty list; never
set it to `null`, which removes every handover skill that names incidents. Incident ids are not
known in advance, so the list comes from a query. The `azure-soc-accelerator` profile reads every
incident the accelerator marked `Confidential` on any row, and every incident routed to its
`purview` responder:

```yaml
lists:
  confidential_incidents: {adapter: azure_soc_accelerator}
```

The `example` profile reads incidents an automation rule tagged Confidential:

```yaml
lists:
  confidential_incidents:
    target: Sentinel
    query: |
      SecurityIncident
      | mv-expand Label = Labels
      | where tostring(Label.labelName) == "Confidential"
      | summarize by Value = IncidentName
```

If the query fails, the handover's incident skills fail with it and report not assessed, so a
broken list never lets a confidential incident be named.

## Datasets and lists

`datasets` and `lists` map each logical dataset to an adapter, your own KQL, or nothing. See
[datasets.md](datasets.md).

## Tokens

Tokens are a free-form map, so add your own whenever a fragment needs a value that differs between
publishers. Two rules keep them safe:

- **The renderer fails on an unresolved placeholder.** If a fragment uses `{{thing}}` and your
  profile has no `thing`, the build stops and names the file. A typo cannot ship.
- **The linter warns on brand leakage.** When you lint a non-default profile, any value from the
  default profile's tokens that survives into your output is reported. That is how the `ldo`
  product infix inside `saldouksprd001` was caught: it is not the word "Libre DevOps", so nothing
  else would have noticed it.

Quote any YAML value that *begins* with `{{`, otherwise the brace reads as a flow mapping:

```yaml
name: "{{brand_short}} Terraform Author"    # quoted, because it starts with a brace
short_description: Writes Terraform to the {{brand_name}} standard.   # fine unquoted
```

## Overriding knowledge

A profile can swap which documents an agent is grounded in, so your standards never collide with
upstream ones:

```yaml
agent_overrides:
  terraform-author:
    knowledge_files:
      - our-terraform-standard.txt
```

Put the files in `m365/knowledge/local/` (gitignored) and reference them as `local/<name>`, or
declare their URLs in `m365/knowledge/sources.yaml` and run `just update-knowledge`. See
[knowledge.md](knowledge.md).

## Overriding capabilities

Branding is not the only publisher-specific thing. **Knowledge source is too.** A public agent uses
scoped `WebSearch`, which reads only what Bing indexes, so an organisation grounding the same agent
in internal documentation has to swap the capability. In an org-mode profile, name a scope and list
the site under `m365.scopes.sharepoint.engineering_standards`:

```yaml
agent_overrides:
  terraform-author:
    capabilities:
      - name: OneDriveAndSharePoint
        scope: sharepoint.engineering_standards
```

Literal nodes (`items_by_url` and the like) work too, in org mode. In store mode the linter fails
any filled scope node.

This replaces that agent's capabilities entirely, and only that agent's. A Premium agent stays
`licence` whatever it uses. On a Basic agent SharePoint moves the tier from `none` to `payg`, so say
so in the same override (`licence_tier: payg`): the linter recomputes the tier and fails a mismatch. A profile naming an agent
that does not exist is rejected, so a rename upstream cannot leave your override silently doing
nothing. The generated build guide follows the override, telling you to add SharePoint sources
rather than website URLs.

The instruction fragments deliberately never name a specific capability, so swapping the source does
not invalidate them. See [knowledge.md](knowledge.md) for choosing the right one.

## App ids

Two publishers must never share an app id, and an id must stay stable across renders or every
install breaks. So ids derive as `uuid5(app_id_namespace, agent_id)`:

- Adding an agent needs no manual GUID. It gets a stable id in every profile automatically.
- Two profiles cannot collide, because their namespaces differ.
- The renderer checks every agent's id across the whole set, even when you render one agent, so a
  collision cannot hide.

`app_ids` overrides the derivation for a specific agent. The default profile uses it to preserve the
ids issued before profiles existed, so existing installs kept working.

## Output routing

| Profile | Rendered | Packages | Committed |
|---|---|---|---|
| `default` | `rendered/m365/<edition>/`, `rendered/security-copilot/` | `dist/default/` | rendered yes, drift gated in CI |
| anything else | `build/<profile>/m365/<edition>/`, `build/<profile>/security-copilot/` | `dist/<profile>/` | no, gitignored |
| test mode | `build/test/<profile>/` | none | no |

`--check` is the drift gate for `rendered/`, so it applies to the default profile only and refuses
any other. Use `just check <profile>` to render and lint one of your own.

## Keeping up with upstream

Your profile is a single file that upstream never touches, so pulling new agents and fixes is a
plain `git pull` followed by `just package <profile>`. Nothing to reapply, nothing to merge.
