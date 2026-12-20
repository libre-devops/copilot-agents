# Sources

Every file in `references/` and `assets/` (except this one), where it came from, its licence,
when it was read and its sha256 as shipped. The code in `scripts/` is MIT. A Microsoft Learn page
whose licence we cannot confirm is used for facts only, in our own words, with its link: no
sentence from it is copied.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `references/bad-cases.yaml` | Our own work | MIT | 2026-12-20 | `d18c896224b83e52083203b040e1f3e10812810173bb87120d426588c32313ba` | None |
| `references/bad-hunt.txt` | Our own work | MIT | 2026-12-20 | `ebdd76e41d6729dcd7d72378c74414e5ed91699aa364b5ae7b81ce00ef0b3e46` | None |
| `references/good-cases.yaml` | Our own work | MIT | 2026-12-20 | `a84e32072c27f8ab864f05e6a9c58ee5325e4dba1a00b237f8e6d009731369fa` | None |
| `references/good-hunt.txt` | Our own work | MIT | 2026-12-20 | `b211b1447586911239065c79307ffd835f23a4ba821c1a0710b9da1f3957707f` | None |
| `references/good-sentinel.txt` | Our own work | MIT | 2026-12-20 | `57ee50bd2565403a5fd9c02e2fe1005dfa478f79f7516091cb2bdbbc90cad604` | None |
| `references/how-it-works.md` | Our own work | MIT | 2026-12-20 | `033d09b377c3a39ac6a88c61d6f4907ccf5deeefd7cadde3a9a83af23eea5981` | None |
| `references/renames.json` | Microsoft Learn, [advanced hunting schema naming changes](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-changes) | Not confirmed: facts only, in our own words (our wording MIT) | 2026-12-20 | `450b24ddfc984870870f754ac32bbd161a31340fb5b4572c287286a2a25ff028` | Old and new names, each as a fact in our own words; no text copied |
| `references/tables-defender.json` | Microsoft Learn, [advanced hunting schema tables](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-tables) and each table's page | Not confirmed: names and types only, which are facts | 2026-12-20 | `cd584e2063a9d18dba6dca641781ddf652989e027b4f2219d16d393ac8f75d4b` | Column names and types only; no descriptions |
| `references/tables-sentinel.json` | Microsoft Learn, [Azure Monitor table reference](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables) and each table's page | Not confirmed: names and types only, which are facts | 2026-12-20 | `4feccfc3583d94d1edf02583e50759ea1eba3cde88a44a6cf2d4a8794092fde9` | Column names and types only; no descriptions |

The files read from a source are rebuilt by the scripts in `extract/`, which is not packaged.
