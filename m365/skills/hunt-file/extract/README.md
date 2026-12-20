# Building the hunt references

`build_hunt.py` reads its sources over the network and writes `references/hunt.schema.json`,
`references/hunt-facts.json` and `assets/hunt.yaml`. The skill's script never uses the network,
and this folder is never packaged.

```sh
python extract/build_hunt.py    # from the skill folder
```

| Output | Read from |
|---|---|
| `hunt.schema.json`, `assets/hunt.yaml` | [xdr-detections](https://github.com/libre-devops/xdr-detections) `schema/` and `templates/`, MIT |
| `hunt-facts.json` days | the [advanced hunting overview](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-overview); written only when the numbers are found on the page, as a fact in our own words |
| `hunt-facts.json` technique map | `KillChainTechniquesHelper.cs` in [Azure-Sentinel](https://github.com/Azure/Azure-Sentinel), MIT |

Last run: 20 December 2026.
