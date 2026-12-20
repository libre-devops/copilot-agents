# Sources

Every file in `references/` and `assets/` (except this one), where it came from, its licence,
when it was read and its sha256 as shipped. The code in `scripts/` is MIT. A Microsoft Learn page
whose licence we cannot confirm is used for facts only, in our own words, with its link: no
sentence from it is copied.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `assets/sentinel-rule.yaml` | Our own work | MIT | 2026-12-20 | `3992dddce9ce1c258701b03aa627fcfc595eddc7541323e4eaea9f69670494ef` | None |
| `assets/xdr-rule.yaml` | [libre-devops/xdr-detections](https://github.com/libre-devops/xdr-detections), `templates/rule.yaml` | MIT | 2026-12-20 | `cde706bbf7edc1f4e1e22eb97b115212fe3f0a753d99ef14386a7be727b0575c` | Copied; header names the source |
| `references/bad-sentinel-arm.json` | Our own work | MIT | 2026-12-20 | `8890ab03a8dde26547118f465ca9ebd06ac219f229542e4b262a784d3a093806` | None |
| `references/bad-sentinel-rule.yaml` | Our own work | MIT | 2026-12-20 | `97c080794ae5e896ef83542d5669d462bd2effab4e4e981fb38d8d3a0d9a0489` | None |
| `references/bad-xdr-rule.yaml` | Our own work | MIT | 2026-12-20 | `cf1824c542fb355762f8449c18aca6e01e6640f9b61b2e966e8a6024181b699c` | None |
| `references/defender-custom-detection.json` | [Create custom detection rules](https://learn.microsoft.com/en-us/defender-xdr/custom-detection-rules), Microsoft Learn, page updated 2026-12-17 | Not confirmed: facts only, in our own words (our wording MIT) | 2026-12-20 | `a5c2a4199aac5bb32e02b9d90dd4e68030bf68b52526346e53f9c19c6d772e0b` | Lookbacks, NRT tables and limits, recommended columns; no text copied |
| `references/good-sentinel-arm.json` | Our own work | MIT | 2026-12-20 | `a84dc6943bbafb97bbc7c399f1b4bf68d5e03c846a799b5d56877207d242faf0` | None |
| `references/good-sentinel-rule.yaml` | Our own work | MIT | 2026-12-20 | `f2823c2e97773a6b7683693a1435d856ce5f06046f21cbae3a54412d0dab4095` | None |
| `references/good-xdr-rule.yaml` | Our own work | MIT | 2026-12-20 | `48bd34001435ca78d4d6e4049be2d5fd81eecd2e1588120eba93bc2837c73271` | None |
| `references/how-it-works.md` | Our own work | MIT | 2026-12-20 | `7deaebfc8bb3af832fc59d13dce85d7d4d25dc6108a4325a9802d745ef175ee8` | None |
| `references/sentinel-arm-rules.json` | [Azure/azure-rest-api-specs, Microsoft.SecurityInsights 2025-10-01-preview](https://github.com/Azure/azure-rest-api-specs/tree/main/specification/securityinsights) | MIT | 2026-12-20 | `24f303093c41c4eaa1770ac83f89e375becae281485d4bd1b0e545bad6794daf` | Alert rule properties resolved from the OpenAPI file; descriptions left out |
| `references/sentinel-limits.json` | Microsoft Learn: [scheduled rules](https://learn.microsoft.com/en-us/azure/sentinel/scheduled-rules-overview), [create rules](https://learn.microsoft.com/en-us/azure/sentinel/create-analytics-rules), [NRT rules](https://learn.microsoft.com/en-us/azure/sentinel/near-real-time-rules) | Not confirmed: facts only, in our own words (our wording MIT) | 2026-12-20 | `7b489cb5d48c3debafb4a339d6fa389861cd784022a49c450dfbfd0dc73671da` | Query and schedule limits; no text copied |
| `references/sentinel-template-rules.json` | [Azure/Azure-Sentinel rule template validator](https://github.com/Azure/Azure-Sentinel/tree/master/.script/tests/detectionTemplateSchemaValidation) | MIT | 2026-12-20 | `e2e59b2ff073b4e5d38d85809a7b69332cc52687994143e97557f0b48ecdf406` | Properties, limits, enums, entity identifiers, messages and the ATT&CK map parsed from the C# source into JSON |
| `references/xdr-custom-detection.schema.json` | [libre-devops/terraform-msgraph-xdr-custom-detection-rules](https://github.com/libre-devops/terraform-msgraph-xdr-custom-detection-rules), `schema/custom-detection.schema.json` | MIT | 2026-12-20 | `3ebba814a7a3553f05a72216a37b71b8e9d2b67183c732e99aa7be95a276f0ae` | Copied; `$comment` names the source |
| `references/xdr-rule-metadata.schema.json` | [libre-devops/xdr-detections](https://github.com/libre-devops/xdr-detections), `schema/rule-metadata.schema.json` | MIT | 2026-12-20 | `26de73b966a4bd10c9df9b133400db06668813f4ac93624f125c256a399c90c6` | Copied; `$comment` names the source |

The files read from a source are rebuilt by the scripts in `extract/`, which is not packaged.
