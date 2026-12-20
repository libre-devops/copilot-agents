# Vendored Microsoft schemas

The JSON schemas Microsoft publishes for Microsoft 365 Copilot agents, kept byte for byte as
downloaded so the hashes below can be checked with `sha256sum schema/microsoft/*.json`.
`.gitattributes` marks these files `-text` because Microsoft serves them with CRLF line endings.

Refresh with `just update-schema`, which rewrites the files and this table. CI runs
`uv run tools/update_schema.py --check` as an advisory job and warns when a published schema
changes in place.

<!-- sources:start -->
| File | Schema | Version | Downloaded | sha256 | Published URL |
|---|---|---|---|---|---|
| `declarative-agent-1.9.schema.json` | Declarative agent manifest | v1.9 | 2026-12-20 | `102abde77894ed0d30c5e097a1b17181a16527865fdcd2f824e2578799abd3a5` | <https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json> |
| `app-manifest-1.31.schema.json` | Microsoft 365 app manifest | 1.31 | 2026-12-20 | `240d4cf3c285b4106bc767cb08daf2a71d833b3e5d20dd078ec4ae7611572ebc` | <https://developer.microsoft.com/json-schemas/teams/v1.31/MicrosoftTeams.schema.json> |
| `plugin-2.4.schema.json` | API and MCP plugin manifest | v2.4 | 2026-12-20 | `ea3016aa4917e1b714454a6a7be9444f8aa7a1923cba0a42343a6fd234a0eb00` | <https://developer.microsoft.com/json-schemas/copilot/plugin/v2.4/schema.json> |
<!-- sources:end -->

## Validated as Draft 7

All three declare `http://json-schema.org/draft-04/schema#` but use later keywords (`const`,
`propertyNames`). A Draft 4 validator skips those keywords and accepts a wrong `version`, an
unknown capability and a misspelt root key. `tools/lint.py` validates every rendered file with
`jsonschema.Draft7Validator`, which enforces them.

One pattern in the app manifest schema, `^[\p{L}][\p{L}0-9._]*$` under `extensionFunctions`, uses a
Unicode property class that Python's `re` cannot compile. The linter skips that one pattern and
says so if a manifest ever reaches it. No agent in this repository uses that part of the manifest.

These files are Microsoft's. They carry no licence statement of their own.
