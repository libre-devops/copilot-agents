# Microsoft 365 agents: Basic edition

A small second line for people with Copilot Chat and no Microsoft 365 Copilot licence. No agents
yet: they are added here as `<id>/agent.yaml` and `<id>/README.md`, rendered into
`rendered/m365/basic/` and packaged into
`dist/<profile>/m365/basic/`.

## Rules

- **Licence tier.** Declare `none`, or `payg` where pay-as-you-go metering is on. The linter
  recomputes the tier from the capabilities and fails a mismatch, and fails `licence`.
- **No skills yet.** It is not confirmed that Copilot Chat users without a licence get agent
  skills, so the renderer fails a Basic agent that lists one.
- **Ids are unique across editions.** A Basic counterpart of a Premium agent is `<id>-basic`.
- Fragments, skills and knowledge are shared with Premium, in `m365/fragments/`, `m365/skills/` and
  `m365/knowledge/`.

See [docs/editions.md](../../../docs/editions.md) and [docs/authoring.md](../../../docs/authoring.md).
