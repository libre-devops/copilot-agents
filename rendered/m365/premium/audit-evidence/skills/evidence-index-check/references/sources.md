# Sources

Every file in `references/` and `assets/`: where it comes from, its licence, when it
was read, its sha256 as shipped, and what was changed. The code in `scripts/` is MIT.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `assets/evidence-index.csv` | Our own work | MIT | 2026-12-20 | `f3315f145dfaca0d72ad80e2087c33a7764cfdbf1bf9a99160ec9b906c41a640` | Written for this skill |
| `references/bad-index.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `b0e086e318d9ea357ec51096704869bb62653466911b72afb11f8010d8478c72` | Written for this skill |
| `references/bad-library.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `9c379c185823a70fbd7cda09a7cf86ef2c0fee59c7d08b350248fabab2c2ce1f` | Written for this skill |
| `references/bad-requests.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `fd70346c42387b410decdf01bcecca586bf97f90abce10a86378f39fa03efd84` | Written for this skill |
| `references/controls.json` | NIST OSCAL content ([usnistgov/oscal-content](https://github.com/usnistgov/oscal-content)): the SP 800-53 Rev 5 catalog and LOW, MODERATE and HIGH baselines, the CSF 2.0 catalog; and the CSF 2.0 informative references from NIST's [CPRT](https://csrc.nist.gov/projects/cprt) export. Each URL and its sha256 are inside the file | Public domain (a work of the US government); the OSCAL content repository also waives rights worldwide under [CC0 1.0](https://github.com/usnistgov/oscal-content/blob/main/LICENSE.md) | 2026-12-20 | `b821fa4d9b32f06ec5feefd824c29f306ab9bfcf942a798b28ab7b389827e4dc` | The same file as evidence-plan's: Ids, titles, families, baselines and withdrawn status kept; base control statements shortened past 700 characters; em dashes in titles written as colons; built by extract/build_controls.py |
| `references/good-index.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `07b426714dd41062e8a4da4564da89dcdc4bbf18cdaed0180b9509d0b137a367` | Written for this skill |
| `references/good-library.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `340582339e66d9a5c220ec33e96af7345d8497a920e0dfca75081c85b86a077b` | Written for this skill |
| `references/good-requests.csv` | Our own work; fictional example values | MIT | 2026-12-20 | `88512f52679008378de8b337d5e2a5da1530cbc8f68efc7821331ae7bcd2852b` | Written for this skill |
| `references/index-format.md` | Our own work | MIT | 2026-12-20 | `743b43e9bac13275cb5c4c947e61bc8685b07c3e9c3c24c2d20e8ebbcbf6e201` | Written for this skill |
