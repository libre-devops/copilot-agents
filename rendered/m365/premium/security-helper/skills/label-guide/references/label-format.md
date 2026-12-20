# The label taxonomy

`label-guide` suggests a label from `taxonomy.yaml`. The file shipped is an EXAMPLE: it uses the
names of Microsoft Purview's default sensitivity labels, with house ranks, descriptions and
markers. Replace it with your organisation's labels before anyone relies on a suggestion.

## Replacing the example

1. Copy the label names exactly as your tenant shows them, sublabels written `Parent \ Child`.
2. Rank them from least to most sensitive, 1 upwards, with no gaps or repeats.
3. Write `use_when` in a sentence a member of staff would recognise.
4. Put each marker under the lowest label it needs.
5. Set `default_label` to the label your label policy applies by default, or remove it.
6. Change `status: EXAMPLE` to `status: LIVE`.
7. Run `python scripts/suggest_label.py --check-taxonomy` and fix every `FAIL`.

## Fields

| Field | Meaning |
|---|---|
| `status` | `EXAMPLE` or `LIVE`. While `EXAMPLE`, every suggestion carries a `CHECK` |
| `default_label` | The label applied when nothing is found: a `CHECK`, never a suggestion |
| `labels[].name` | The label's name as users see it |
| `labels[].rank` | 1 is least sensitive |
| `labels[].use_when` | When to choose it, in plain words |
| `labels[].chosen_by_person` | `true` for labels the script never suggests, such as ones that name people |
| `labels[].markers[].detector` | `payment-card`, `iban`, `email-address` or `secret` |
| `labels[].markers[].at_least` | How many the text must hold before the marker counts |
| `labels[].markers[].keywords` | Words or phrases, matched as whole words, any case |

## Detectors

- `payment-card`: 13 to 19 digits, in groups separated by single spaces or hyphens or none, that
  pass the Luhn check.
- `iban`: two letters, two check digits and up to 30 letters or digits, spaces allowed every four,
  whose check digits pass the mod 97 test. Country lengths are not checked.
- `email-address`: anything shaped like `name@domain.tld`.
- `secret`: any of these, each counted once:
  - a private key block (`-----BEGIN ... PRIVATE KEY-----`);
  - an Azure storage `AccountKey=` or a `SharedAccessKey=` value in a connection string;
  - a shared access signature: `sig=` with another SAS parameter (`sv=`, `se=`, `sp=` and the
    like) before it;
  - a JSON web token (three dot-separated parts, the first two starting `eyJ`);
  - a GitHub token (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` and 36 characters, or `github_pat_`);
  - a Slack token (`xoxb-`, `xoxp-` and the other `xox?-` forms);
  - an AWS access key id (`AKIA` or `ASIA` and 16 capitals or digits);
  - `password`, `secret`, `token`, `api key` or `client secret` followed by `=` or `:` and a value.

Found values are never printed whole: card numbers and IBANs show their last four characters, and a
secret shows only its type, the fixed prefix of its format and its length.
