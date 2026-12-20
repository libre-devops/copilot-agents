# Sources

The code in this skill is MIT, like the rest of this repository. The data in `references/` comes
from the sources below, each under its own licence. The `extract/` scripts in this skill's
repository folder rebuild every data file and record what they read.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `regions.json` | Azure/terraform-azurerm-avm-utl-regions, `modules/cached-data/locations.tf.json` at commit `2c25cc0` (2026-11-16) | MIT, (c) Microsoft Corporation, in `LICENSE-avm-utl-regions.txt` | 2026-12-20 | `9c0f250cb5d4e1d977e0e1942df7304add289d2001f0a4363bb3cca5a01df3c5` | Names, display names, geography, location, category, zones, pairs, coordinates and geo codes kept; ids left out |
| `regions.json` | Azure/terraform-azurerm-avm-utl-regions, `locals.geo.codes.tf.json` at commit `2c25cc0` (2026-11-16) | MIT, (c) Microsoft Corporation, in `LICENSE-avm-utl-regions.txt` | 2026-12-20 | `954ff22abe8799c722764c08446ad52c4a2b1e425b78675dd7f7cd26b00786c3` | Names, display names, geography, location, category, zones, pairs, coordinates and geo codes kept; ids left out |
| `how-it-works.md` | written for this skill | MIT, this repository |  | `` |  |
