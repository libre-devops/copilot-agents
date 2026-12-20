# Sources

Every file in `references/` and `assets/`: where it comes from, its licence, when it
was read, its sha256 as shipped, and what was changed. The code in `scripts/` is MIT.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `references/bad-evidence-map.yaml` | Our own work; fictional example values | MIT | 2026-12-20 | `2a0e6428ad79a1034143ba28feff4a889a072b8cc135a241ab943d30cac97b66` | Written for this skill |
| `references/controls.json` | NIST OSCAL content ([usnistgov/oscal-content](https://github.com/usnistgov/oscal-content)): the SP 800-53 Rev 5 catalog and LOW, MODERATE and HIGH baselines, the CSF 2.0 catalog; and the CSF 2.0 informative references from NIST's [CPRT](https://csrc.nist.gov/projects/cprt) export. Each URL and its sha256 are inside the file | Public domain (a work of the US government); the OSCAL content repository also waives rights worldwide under [CC0 1.0](https://github.com/usnistgov/oscal-content/blob/main/LICENSE.md) | 2026-12-20 | `b821fa4d9b32f06ec5feefd824c29f306ab9bfcf942a798b28ab7b389827e4dc` | Ids, titles, families, baselines and withdrawn status kept; base control statements shortened past 700 characters; em dashes in titles written as colons; built by extract/build_controls.py |
| `references/evidence-map.yaml` | Our own work. Each item links the Microsoft Learn page that documents its command or table | MIT | 2026-12-20 | `04cc6619589d09be15bfe3b70c24de864249b034322a2827cdd8371772d5a631` | Written for this skill; the `verify` terms are command, table or column names, checked by extract/verify_evidence.py |
| `references/framework-notes.md` | Our own work | MIT | 2026-12-20 | `581ea0d5fd96509fb8e26fd2357ffc859da720df6fb1ef7f277b54a9fc310b9f` | Written for this skill |
