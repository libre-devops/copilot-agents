# Recording Microsoft's default label names

`build_default_labels.py` writes `references/microsoft-default-labels.json`. It is never packaged
with the skill.

| | |
|---|---|
| Source | Microsoft Learn, "Learn about the default sensitivity labels and policies to protect your data", `https://learn.microsoft.com/en-us/purview/default-sensitivity-labels-policies`, read as Markdown |
| Read | 20 December 2026 (the page's own update date, 8 December 2026, is recorded in the file) |
| Licence | Microsoft Learn terms of use. No open licence was found for this page, whose source repository is not public, so the file records only label names, their table order, the default label and the payment card counts. None of the page's descriptions or other text is copied |

## What it records

- The label names from the page's "Default sensitivity labels" table, in table order. The order is
  the table's, not a priority or a rank.
- The default label of the default label policy.
- The payment card counts and labels of the default client-side auto-labeling recommendation.

The run stops if the table's first column is renamed, if fewer than five labels are read, or if a
sentence a value is read from is missing. The house taxonomy in `references/taxonomy.yaml` uses
these names; the tests fail if it names a label not in this file, or if its payment card counts
differ from Microsoft's defaults.

## Run it

```sh
python extract/build_default_labels.py            # rebuild references/microsoft-default-labels.json
python extract/build_default_labels.py --check    # exit 1 when the page's values have changed
```
