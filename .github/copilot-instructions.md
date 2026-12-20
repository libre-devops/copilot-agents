# Instructions for GitHub Copilot

This repository's instructions for AI coding assistants are in [`AI.md`](../AI.md) at the root
(and, word for word, in `AGENTS.md`, which the Copilot coding agent also reads). Read `AI.md`
before suggesting or making any change here.

The rules that matter most:

- Never add a manifest field, limit or API claim from memory: check the live source and record it
  in `docs/platform-notes.md`.
- Branding and data stay in the profile: use `{{token}}`, `{{profile.<path>}}`, `{{dataset:X}}` or
  `{{list:X}}`, never an organisation's name, URL, table or watchlist.
- `rendered/` is generated: edit the sources and run `uv run tools/render.py`. Keep
  `uv run just validate` and `uv run just test` green.
- Security Copilot agents are read only, and nothing in the toolchain signs in to a tenant.
- UK English, and no em or en dashes anywhere.
- No AI attribution in commits or PRs.
