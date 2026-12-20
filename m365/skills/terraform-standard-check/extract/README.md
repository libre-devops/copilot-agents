# Building the standard rules

`build_standard.py` reads the house Terraform standard as MDX from its public repository and writes
`references/standard-rules.json`: each rule the check enforces, the section it sits in and the
sentence that states it, with the source URL, licence (MIT), read date and sha256 of what was read.
It needs network access; the skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_standard.py    # from the skill folder
```

A rule is written only when its sentence is on the page. If the standard changes a sentence the
build stops; update `RULES` and the check together, then review the diff.

Last run: 20 December 2026.
