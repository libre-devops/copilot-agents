# Sources

Every file in `references/` and `assets/` (except this one), where it came from, its licence,
when it was read and its sha256 as shipped. The code in `scripts/` is MIT. A Microsoft Learn page
whose licence we cannot confirm is used for facts only, in our own words, with its link: no
sentence from it is copied.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `assets/hunt.yaml` | [libre-devops/xdr-detections](https://github.com/libre-devops/xdr-detections), `templates/hunt.yaml` | MIT | 2026-12-20 | `dbfc5c53b86186f03948137f9142c5ccb4a5d74b1bbf1cf32dd0cc1f7b6889cb` | Copied; header names the source |
| `references/bad-hunt.yaml` | Our own work | MIT | 2026-12-20 | `83d8aeab9b2c9bbb835e5c8cf7f5ffc3d8fd2f21ee7405092b0afb0234fa32ab` | None |
| `references/good-hunt.yaml` | Our own work | MIT | 2026-12-20 | `87de28b92b825434e0701d91aa46bf1c7285f4f90cfe71edf3f9a037602e9459` | None |
| `references/hunt-facts.json` | `days`: [Advanced hunting overview](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-overview), Microsoft Learn. `technique_tactics`: [Azure/Azure-Sentinel rule template validator](https://github.com/Azure/Azure-Sentinel/tree/master/.script/tests/detectionTemplateSchemaValidation), `KillChainTechniquesHelper.cs` | `days`: Not confirmed: facts only, in our own words (our wording MIT). `technique_tactics`: MIT | 2026-12-20 | `9c940f6fbad772a774f32aadfc9edffeb9895628d7ddbefddcfbf62ed391984d` | Retention days as a fact in our own words; the technique map parsed from C# into JSON |
| `references/hunt.schema.json` | [libre-devops/xdr-detections](https://github.com/libre-devops/xdr-detections), `schema/hunt.schema.json` | MIT | 2026-12-20 | `2d2910fb44e6dfe47af99f6014e9a798ef3e50999f853b06923dd6ffe8000f74` | Copied; `$comment` names the source |

The files read from a source are rebuilt by the scripts in `extract/`, which is not packaged.
