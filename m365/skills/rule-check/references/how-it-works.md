# What the rule check reads, and where each rule comes from

## Three layouts

| Layout | Use it for | Checked against |
|---|---|---|
| `xdr` | a Defender XDR custom detection kept as code in the xdr-detections layout (one YAML file per rule, deployed by the Terraform module) | `xdr-custom-detection.schema.json`, `xdr-rule-metadata.schema.json`, `defender-custom-detection.json` |
| `sentinel-yaml` | a Sentinel analytics rule template in the Azure-Sentinel layout (`queryFrequency: 1h`, `relevantTechniques`) | `sentinel-template-rules.json`, `sentinel-limits.json` |
| `sentinel-arm` | an ARM template or resource of type `Microsoft.SecurityInsights/alertRules` (`queryFrequency: PT1H`, `techniques`) | `sentinel-arm-rules.json`, `sentinel-template-rules.json`, `sentinel-limits.json` |

The layout is worked out from the file's keys; pass `--format` when it guesses wrong.

## Sources

| File | Source | Licence |
|---|---|---|
| `xdr-custom-detection.schema.json` | [terraform-msgraph-xdr-custom-detection-rules](https://github.com/libre-devops/terraform-msgraph-xdr-custom-detection-rules) `schema/` | MIT |
| `xdr-rule-metadata.schema.json`, `assets/xdr-rule.yaml` | [xdr-detections](https://github.com/libre-devops/xdr-detections) `schema/` and `templates/` | MIT |
| `sentinel-template-rules.json` | the template validator in [Azure-Sentinel](https://github.com/Azure/Azure-Sentinel/tree/master/.script/tests/detectionTemplateSchemaValidation), the code that checks every rule template contributed there | MIT |
| `sentinel-arm-rules.json` | the `Microsoft.SecurityInsights` REST API specification in [azure-rest-api-specs](https://github.com/Azure/azure-rest-api-specs) | MIT |
| `defender-custom-detection.json` | [Create custom detection rules](https://learn.microsoft.com/en-us/defender-xdr/custom-detection-rules) | facts in our own words, each with its link |
| `sentinel-limits.json` | [Scheduled analytics rules](https://learn.microsoft.com/en-us/azure/sentinel/scheduled-rules-overview), [Create analytics rules](https://learn.microsoft.com/en-us/azure/sentinel/create-analytics-rules), [NRT rules](https://learn.microsoft.com/en-us/azure/sentinel/near-real-time-rules) | facts in our own words, each with its link |

`extract/build_rules.py` rebuilds every file; each records the date it was read.

## Defender XDR rules

- The whole file against the custom detection schema: keys, types, the `frequency` values, the
  severities, the ATT&CK tactics and technique ids, and at least one of `accounts`, `hosts`,
  `mailboxes` or `ips` in `entity_mappings`.
- The `metadata` block against the rule metadata schema. A file with no block is a `CHECK`, since
  only the xdr-detections repository requires one.
- `frequency` gives a fixed lookback (four hours for `PT1H`). A time filter longer than the
  lookback is a `CHECK`: those rows are ignored.
- `PT0S` (Continuous, NRT): one table only, from the supported list; no `join`, `union` or
  `externaldata`; no comments; not `LatestDeliveryLocation` or `LatestDeliveryAction`.
- Every mapped column and custom detail must come out of the query. When the query shapes its
  output with `project` or `summarize`, a column missing after it is a `FAIL`.
- Defender recommends `Timestamp` and `ReportId` in the output, and `DeviceId` for `Device`
  tables. A shaped output without them is a `CHECK`.
- A technique listed under a tactic it does not belong to, by the Sentinel validator's ATT&CK map,
  is a `CHECK`. Defender does not refuse it.

## Sentinel rules

- Required properties per kind (`Scheduled`, `NRT`), lengths, enums and the `id` GUID.
- `queryFrequency` and `queryPeriod` from 5 minutes to 14 days, the lookback at least the
  interval, and at least an hourly interval when the lookback is 2 days or more.
- `triggerOperator` and `triggerThreshold` (0 to 10,000).
- The query: 1 to 10,000 characters, no `search *` or `union *`.
- Entity mappings: 1 to 10 entities, 1 to 3 identifiers each, each identifier valid for its type,
  and one of the identifier sets that type requires (`FullName`, `Sid`, `Name`, `AadUserId`, `PUID`
  or `ObjectGuid` for an Account).
- Custom details: up to 20, keys and values as Log Analytics column names.
- `alertDetailsOverride`: up to 3 `{{column}}` placeholders, each a column of the output.
- Every technique needs one of its tactics in `tactics`.
- ARM: properties against the REST API specification (required, types, enums), ISO 8601
  durations, read-only properties, and ARM expressions (`[parameters('x')]`), which are listed as
  `CHECK` and not checked.

## What it cannot see

- Whether a column exists in the table: run `kql-column-check` on the same file.
- Whether the query parses or finds what it should: run the test cases in the Kusto emulator, then
  the query over a bounded time range in the product.
- Which column a `summarize` really outputs when the name also appears inside a function call.
- Tenant settings: licences, connectors, device groups, the NRT rule count already in use.
