# Extract: the control lists

Not packaged with the skill. `references/controls.json` is written by
`m365/skills/evidence-plan/extract/build_controls.py`, which writes the same file into both
skills, from NIST's public domain OSCAL and CPRT publications. See that folder's README for the
sources, the licence and how to refresh it. A test checks the two copies are identical.
