# How the region check works

## The data

`regions.json` holds one record per physical region from the Azure Resource Manager locations list,
as cached by the Azure Verified Modules regions utility (`modules/cached-data/locations.tf.json`,
MIT). The list is what one subscription could see when it was read, so a restricted or brand new
region can be missing. Resource ids are dropped.

| Field | From |
|---|---|
| `name`, `display_name` | the location's name and display name |
| `geography`, `geography_group`, `physical_location`, `category` | the location's metadata (`category` is `regionCategory`: Recommended or Other) |
| `zones` | the number of logical zones in `availabilityZoneMappings`; 0 means none |
| `paired_region` | the first entry of `metadata.pairedRegion` |
| `latitude`, `longitude` | the location's metadata; the distance between two regions is the great-circle distance between them |
| `geo_code` | the short geo code from the utility's `locals.geo.codes.tf.json` |

## Checks

| Check | Runs with | Finds |
|---|---|---|
| regions known | always | a name that matches no programmatic or display name, with the nearest names |
| zones | `--zones` | a region with no availability zones |
| residency | `--geography` | a region outside the geography, or a geography the data does not have |
| pairing | `--pair` | the same region twice, a pair that is not Azure's pair, a pair across geographies, a pair where only one region has zones |

## What it cannot see

- Which services, SKUs and zone-redundant options each region offers, quota, and prices.
- Access restrictions on a region, beyond its absence from the list.
- Changes since the cache date the `INFO` line gives.
