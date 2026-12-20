# Tools

Each script carries a PEP 723 header, so `uv run tools/<script>.py` resolves its own dependencies.
The `just` recipes call them; you rarely need them directly.

| Script | What it does |
|---|---|
| `render.py` | Renders both platforms for a profile. `--check` is the drift gate, `--platform` picks one half, `--test-mode` renders the Security Copilot KQL for the emulator. The profile's `m365.mode` decides the scopes and embedded knowledge |
| `lint.py` | Validates a rendered tree: vendored schemas as Draft 7, store policy 1140.9, one name, the edition's licence tier rules, skills and their licence records, icons, brand leakage; the Security Copilot half through `tools/sca/` |
| `package.py` | Writes `dist/<profile>/`: deterministic app package zips per edition, one zip per skill, the Security Copilot packages, `SHA256SUMS` |
| `common.py` | Paths, editions, profile loading and validation, schema validation, text rules, licence tiers |
| `skills.py` | The Agent Skills rules and limits |
| `new_profile.py` | Creates a profile by asking for each value, with defaults |
| `rebrand.py` | Rewrites the repository for a fork, including the Security Copilot names; keeps the `ldo` CLI, its `--ldo` flag and `LDO` override as written |
| `ai_instructions.py` | `just ai`: writes `AGENTS.md` from `AI.md`; `--check` fails when it is out of date |
| `rebrand_check.py` | `just rebrand-check`: rebrands a scratch copy, then runs the gate there |
| `update_schema.py` | Refreshes the vendored Microsoft schemas, or checks them for drift (`--check`) |
| `release_notes.py` | Prints a version's CHANGELOG section and checks it matches the tag and `pyproject.toml` |
| `make_icons.py` | Draws the colour and outline icons in the profile's colour, with no image library |
| `fetch_knowledge.py`, `localise_knowledge.py` | Refresh and rebrand the knowledge packs |
| `quickstart.py` | Knowledge, profile, render and lint in one command, then the first build guide |
| `sca/` | The Security Copilot half: render, lint, package and test mode. `render.py`, `lint.py` and `package.py` call it when present |

Without `tools/sca/`, the Microsoft 365 half still renders, lints and packages, and each tool says it
skipped the other half.

`tests/` holds pytest for all of them; every test runs on a scratch copy of the repository.
