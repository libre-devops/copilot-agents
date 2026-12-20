# Building the region data

`build_regions.py` writes `references/regions.json`. It needs network access; the skill's scripts
never do, and this folder is never packaged.

```sh
python extract/build_regions.py    # from the skill folder
```

| Read from | What it gives | Licence |
|---|---|---|
| `modules/cached-data/locations.tf.json` in Azure/terraform-azurerm-avm-utl-regions | the Azure Resource Manager locations list | MIT |
| `locals.geo.codes.tf.json` in the same repository | the short geo code per region | MIT |

The build records the commit that last changed the locations file, keeps physical regions only and
drops resource ids. It stops when fewer than 50 regions are read. Review the diff before committing.

Microsoft's regions list on Learn has more regions (restricted ones included), but its source
repository returned 404 on 20 December 2026, so its licence could not be confirmed and it is not
used.

Last run: 20 December 2026. 63 regions, 40 with availability zones, data cached 16 November 2026.
