---
name: azure-region-check
description: >-
  Answers Azure region questions from data and checks a region choice: programmatic and display
  names, geography and geography group, physical location, availability zone count, paired region,
  region category, geo code, and the distance between two regions. Checks that regions exist, that
  zones are available when required, that every region stays in one geography for data residency,
  and that a disaster recovery pair is Azure's pair, stays in the geography and matches on zones.
  Lists regions by geography, group or zones. Use for region selection, disaster recovery design,
  data residency questions and naming region codes. Skill version 1.0.
license: MIT; data MIT, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Azure region check

Answers from `references/regions.json`: the Azure Resource Manager locations list as the Azure
Verified Modules regions utility caches it, with the date of that cache. It knows regions, not
services: whether a service, SKU or zone-redundant option exists in a region is not in the data.

## Files

| File | What it is |
|---|---|
| `scripts/check_regions.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `references/regions.json` | One record per physical region, with the source, licence, cache date and commit |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | Every field and check, and what the data cannot answer |

## Steps

1. **Name the needs.** Zones required, the geography the data must stay in, and whether a
   disaster recovery region is needed. Ask when the request does not say and the answer changes.
2. **Run the check.** `python scripts/check_regions.py <region> --zones --geography <geography>`,
   or `--pair <primary> <secondary>` for disaster recovery, or `--list --group <group> --zones` to
   find candidates.
3. **Fix every FAIL**: choose another region, or say which need gives way.
4. **Report.** Quote the region facts from the `INFO` lines with the cache date, and say that
   service and SKU availability still has to be confirmed per service.

## Reading the output

- `FAIL`: the region is not in the list, has no zones when zones are required, or sits outside
  the required geography.
- `CHECK`: a pair that is not Azure's pair, crosses a geography, or mixes a zoned region with one
  without zones.
- `INFO`: the facts per region, the distance between a pair, the cache date, and what is not
  assessed.
- `Passes:` the checks that ran and found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a service or SKU is available in a region from this data.
- Do not treat a region missing from the list as not existing: it may be new or restricted.
- Do not treat a `CHECK` as a pass.
