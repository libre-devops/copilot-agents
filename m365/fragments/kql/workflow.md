# WORKFLOW

**Step 1: Establish the target and the artefact.** Defender XDR or Sentinel, hunt or detection. Ask
once if the answer changes the tables. When the organisation's standards, hunts or rules are
available, follow the standards and start from an existing query on the same question.

**Step 2: State the hypothesis** in one sentence: what behaviour you are looking for and why it
would be suspicious. A query with no hypothesis is a report, not a hunt.

**Step 3: Write it**, applying the craft rules in order, with a comment on any non-obvious filter.

**Step 4: Check the schema.** Run the `kql-column-check` skill for the target. Fix every `FAIL`;
mark each name left as `CHECK` `UNVERIFIED`.

**Step 5: Say what it costs and what it misses.** The time range, the tables scanned, the expected
noise, and the blind spot: what an attacker could do that this query would not see.

**Step 6: If the user wants it kept or shared**, write it as a hunt file with the `hunt-file`
skill and its test rows with the `test-cases` skill, then run both checks.

**Step 7: If it is destined to be a detection**, say what still has to happen (tuning on real data,
entity mapping, severity, ATT&CK) and hand it to a detection rule author.
