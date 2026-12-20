# Roadmap

What is planned, and what is blocked on the platform rather than on effort. Nothing here is a
commitment or a date.

## Next

- **Security Copilot, release 2.** `agent-estate-review` (needs the Agent 365 `AgentsInfo` table),
  `data-source-health` and `posture-report`. Then `ticket-bridge`, the first agent that writes.
- **Microsoft 365, release 2.** `board-pack` and a Conditional Access reviewer.
- **Behaviour runs.** Each agent ships behaviour cases for a tenant. A scripted runner for an
  organisation's own tenant, reporting pass rates per model, would make them repeatable.
- **Instruction budget in pull requests.** The render prints the spend; a pull request comment would
  show a change that eats the last of the headroom before merge.
- **Real branding assets.** The icons are a generated chevron on the profile's accent colour.

## Deploying agents unattended

Not possible today. Both platforms publish through delegated sign-in only:

- Microsoft 365: Graph `POST /appCatalogs/teamsApps` creates and publishes an app package, with
  delegated permissions only ([teamsApp publish](https://learn.microsoft.com/en-us/graph/api/teamsapp-publish),
  checked 2026-12-20). No application permission means no service principal and no workload
  identity, so no unattended pipeline. Agent Builder agents have no create API at all.
- Security Copilot: no API creates or publishes an agent. Graph beta lists plugins only, delegated.

So this repository ends at reproducible packages (deterministic zips, `SHA256SUMS`, attested
releases) and a human uploads them. A Terraform `local-exec` around a delegated token would be a
script in a Terraform costume: no plan, no drift detection, and state that lies after a portal
change.

What would change the answer: application permissions on the Graph publish call, or a first-class
agent resource in a Terraform provider. If either ships, wire it into a `just publish <profile>`
recipe and update [platform-notes.md](platform-notes.md).

## Waiting on Microsoft

- **`EmbeddedKnowledge`.** Supported behind `--with-embedded-knowledge`, off by default because the
  1.9 reference still says embedded files are not enabled.
- **Actions in Agent Builder.** Not supported; an agent that needs actions is built in Copilot
  Studio or as an app package.
- **`worker_agents`.** Still marked preview in the 1.9 reference. A coordinator with workers is the
  documented answer to the 8,000 character cap.
- **Cases through an API.** The Defender case API is Graph beta only. The `cases` dataset reads
  `SecurityCaseEvent` until it reaches v1.0.

## Not planned

- **A hosted service.** This is a repository of definitions.
- **Bypassing the instruction budget** by moving instructions into knowledge. See
  [instruction-budget.md](instruction-budget.md).
- **Writes from Security Copilot agents in 1.0.0.** Containment and ticket changes stay proposals
  in text for a person to act on.
