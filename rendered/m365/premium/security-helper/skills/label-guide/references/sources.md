# Sources

Every file in `references/`, where it came from and under what licence. The scripts are MIT.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `bad-text-cards.txt` | A fictional text with test card numbers and an IBAN, for the tests | Our own work, MIT | 2026-12-20 | `0f5b53641edeb4cae8cf511e471dec0b307e00148c0b00ad847d455c2b750906` | None |
| `bad-text-secret.txt` | A fictional text with a made-up password, for the tests | Our own work, MIT | 2026-12-20 | `45074779ba114aafe7a5af1246e3adea468f46089c53a83275d34e6f97c86825` | None |
| `good-text-internal.txt` | A fictional internal text, for the tests | Our own work, MIT | 2026-12-20 | `e353b7b7fed704d12fe426c2f0e3bcff7e38574c9bddf6c4caef1d149fb40cc1` | None |
| `good-text-public.txt` | A fictional public text, for the tests | Our own work, MIT | 2026-12-20 | `5845b42c49620c2cc49ad71322f4a047f24e8f65acb719c35c0a3cf3abfe44e5` | None |
| `label-format.md` | The taxonomy's fields and detectors | Our own work, MIT | 2026-12-20 | `5e4fbe13febc150843c4c6cd600ce3092466434d8e8568243dc2852f2b05ecac` | None |
| `microsoft-default-labels.json` | Microsoft Learn, [Default sensitivity labels and policies](https://learn.microsoft.com/en-us/purview/default-sensitivity-labels-policies), page updated 8 December 2026, read by `extract/build_default_labels.py` | Microsoft Learn terms of use; no open licence found for this page, so facts only | 2026-12-20 | `03eaf6e65d2a8ad023ef70d445aa1535a3a3b79063c04eeb895934f1fb2e63ae` | Label names, their table order, the default label and the payment card counts recorded as facts; none of the page's text |
| `taxonomy.yaml` | EXAMPLE taxonomy: house ranks, descriptions and markers; the label names are the facts recorded in `microsoft-default-labels.json` | Our own work, MIT | 2026-12-20 | `006004bcfb7488d10cebef81e8fe4914ad2ea07374acf07629da7a12c85d6ae3` | None |

The secret formats the script looks for (GitHub, Slack, AWS, JSON web tokens, Azure storage keys and
shared access signatures) are the public shapes of those formats, written as our own patterns.
