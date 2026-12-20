# Building the rule references

`build_rules.py` reads every source over the network and writes the JSON files in `references/`
and `assets/xdr-rule.yaml`. The skill's scripts never use the network, and this folder is never
packaged.

```sh
python extract/build_rules.py    # from the skill folder, under a minute
```

| Output | Read from |
|---|---|
| `xdr-custom-detection.schema.json`, `xdr-rule-metadata.schema.json`, `assets/xdr-rule.yaml` | libre-devops GitHub repositories, MIT |
| `sentinel-template-rules.json` | the C# template validator in Azure/Azure-Sentinel, MIT: properties, attributes, enums, the entity identifier map, the technique to tactic map and the validator messages, parsed from the code |
| `sentinel-arm-rules.json` | the Microsoft.SecurityInsights OpenAPI file (2025-10-01-preview, the newest with NRT rules) in Azure/azure-rest-api-specs, MIT |
| `defender-custom-detection.json`, `sentinel-limits.json` | Microsoft Learn pages read as Markdown; each limit is written as a fact in our own words, only when a short pattern for it is on the page |

The build stops when a source changes shape, rather than writing a partial file. Review the diff
before committing.

Last run: 20 December 2026.
