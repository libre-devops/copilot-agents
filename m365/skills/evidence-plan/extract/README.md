# Extract: the control lists and the evidence map check

Not packaged with the skill. These scripts need the network; the skill's scripts never do.

| Script | What it does | Writes |
|---|---|---|
| `build_controls.py` | Reads NIST SP 800-53 Rev 5 (catalog and LOW, MODERATE, HIGH baselines) and NIST CSF 2.0 from NIST's OSCAL content, and the CSF to SP 800-53 family references from NIST's CPRT export | `references/controls.json` here and in `evidence-index-check` (identical copies) |
| `verify_evidence.py` | Fetches the page each item in `references/evidence-map.yaml` cites and checks the named command, table or setting appears on it; `--write` records the date or `UNVERIFIED` | `references/evidence-map.yaml` (`verified` values only) |

## Sources and licence

| Source | URL | Licence |
|---|---|---|
| SP 800-53 Rev 5 catalog (OSCAL) | `https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json` | Public domain (US government work); CC0 1.0 waiver in the repository's `LICENSE.md` |
| SP 800-53 Rev 5 LOW, MODERATE, HIGH baseline profiles | the `*-baseline_profile.json` files beside the catalog | as above |
| CSF 2.0 catalog (OSCAL) | `https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/CSF/v2.0/json/NIST_CSF_v2.0_catalog.json` | as above |
| CSF 2.0 informative references (CPRT export) | `https://csrc.nist.gov/extensions/nudp/services/json/nudp/framework/version/csf_2_0_0/export/json?element=all` | Public domain (US government work) |

`controls.json` records each URL, the sha256 of what was read, and the read date. ISO/IEC 27001,
SOC 2 and CIS texts are not used: their licences do not allow it.

## Refresh

```sh
python extract/build_controls.py
python extract/verify_evidence.py --write
```

Read the diff before committing. A control NIST withdrew or renumbered shows up there.
