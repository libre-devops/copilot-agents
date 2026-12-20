# Contributing

## Setting up

```bash
uv sync                  # .venv with just, pyyaml, jsonschema, ruff and pytest
uv run just validate
uv run just test
```

[`uv`](https://docs.astral.sh/uv/) is the only prerequisite, plus Podman or Docker for the Kusto
emulator (`uv run just sca-test`).

## Before you open a pull request

```bash
uv run just render       # re-render after changing a fragment, skill, agent or profile
uv run just validate     # the drift gate, then lint
uv run just test         # pytest for the tools and every skill script
uv run just sca-test     # every KQL case, if you changed Security Copilot KQL or a dataset
```

Commit `rendered/` with its source: CI fails if it does not match a fresh render, because
`rendered/` is the drop-in delivery path for people who never run the toolchain.

## What a good change looks like

- **Sourced.** A new or changed manifest field, limit or platform claim cites the Microsoft page and
  the date checked. Where Microsoft's pages disagree, record it in `docs/platform-notes.md`.
- **Inside the budget.** Microsoft 365 `instructions` cap at 8,000 characters. Do not free room by
  moving instructions into knowledge: see `docs/instruction-budget.md`.
- **Tested.** A skill script has tests in its `tests/`; a KQL skill or dataset adapter has emulator
  cases. If you change instructions, say in the pull request what you ran in a tenant, or "not
  tested".
- **UK English, no em dashes or en dashes.** No URLs, emoji or instructional phrases in Microsoft 365
  agent text (store policy 1140.9). The linter enforces both.

## AI coding assistants

The instructions for any AI coding assistant are in `AI.md`. Edit that file, then run
`uv run just ai` to write `AGENTS.md` from it; `just validate` fails when the two differ.
`CLAUDE.md` imports `AI.md` and `.github/copilot-instructions.md` points to it. No AI attribution
in commits or pull requests.

## Branding

Never hardcode an organisation's name, URL, colour or product code in a fragment, skill or agent.
Use a `{{token}}` or `{{profile.<path>}}` and give it a value in `profiles/default.yaml`. Profiles
other than the three tracked ones are gitignored on purpose: do not add exceptions for them.

## Adding an agent

See [docs/authoring.md](./docs/authoring.md).

## Attribution

All contributions are your own work. Do not add AI attribution trailers or footers to commits, pull
requests or any artefact in this repository.
