# Profiles

A profile is everything about an agent that is not its behaviour: who publishes it, what it is
called, which app ids it claims, the Security Copilot names and cost controls, and where each
dataset comes from.

| File | What it is |
|---|---|
| `default.yaml` | Libre DevOps. Renders into the committed `rendered/` tree, which CI gates on |
| `example.yaml` | A fictional organisation to copy, mapping its own tables and lists. Generic on purpose |
| `azure-soc-accelerator.yaml` | The default plus the `ticket_ledger` dataset from azure-soc-accelerator |

## Adding your own

```bash
uv run just new-profile acme
```

**Anything you add here is gitignored.** `.gitignore` allowlists the three files above by name, so
an internal or customer profile cannot reach a public repository unless someone deliberately adds
an exception.

Every profile is validated against `schema/profile.schema.json`. Full reference in
[docs/profiles.md](../docs/profiles.md).
