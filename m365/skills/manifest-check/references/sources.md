# Sources

Every file in `references/` and `assets/`: where it comes from, its licence, when it
was read, its sha256 as shipped, and what was changed. The code in `scripts/` is MIT.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `references/bad-declarativeAgent.json` | Our own work; fictional example values | MIT | 2026-12-20 | `69fb5c7f26157dc653e0ce6efa80770bec1ecbb271113284d8f1282ed94745e8` | Written for this skill |
| `references/bad-manifest.json` | Our own work; fictional example values | MIT | 2026-12-20 | `d856f3ddde7898c415876c4e5626541c512163f7ce95bf8d177b46d938ff1556` | Written for this skill |
| `references/good-declarativeAgent.json` | Our own work; fictional example values | MIT | 2026-12-20 | `b0ee9a9aad138d6f81e1f691cf913a717ef5920c8aec81c060d0bb52761e4c22` | Written for this skill |
| `references/good-manifest.json` | Our own work; fictional example values | MIT | 2026-12-20 | `cb3007d3cbb8dfeb2379ca8747c55a39608e9ef31e9e9db5fb72f7ec50183e61` | Written for this skill |
| `references/policy-rules.json` | Our own work, from the Microsoft Learn pages each rule links | MIT | 2026-12-20 | `839c8aa8d05f54bb0b520cd7bd8a1fbc6dd892ea5bd74475c65aa5b459686c6f` | Facts only, in our own words, each with its page link; no sentences copied |
| `references/rules.md` | Our own work, linking the schemas and Microsoft Learn pages | MIT | 2026-12-20 | `bacad1340c2b77066149a6ec0047ccd7636e0952250980d1215d8a6a32f8b856` | Facts only, in our own words, each with its page link; no sentences copied |
| `references/schema-rules.json` | Microsoft's published [declarative agent schema v1.9](https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json) and [app manifest schema v1.31](https://developer.microsoft.com/json-schemas/teams/v1.31/MicrosoftTeams.schema.json); the sha256 of each is inside the file | The schemas carry no licence statement; only facts are kept | 2026-12-20 | `b4d4e8924ee43506d62bcc5d4fed5a41efc426d2985ac7514bff2bd05f313e50` | Key names, enum values and limits extracted by extract/build_schema_rules.py; no schema text copied |
