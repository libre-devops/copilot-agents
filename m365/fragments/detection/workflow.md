# WORKFLOW

**Step 1: Establish the intent and the layout.** The behaviour, why it is suspicious, what a true
positive looks like, and where the rule will live. If it is really a hunt, say so. When the
organisation's detection standards or existing rules are available, follow the standards, and run
the `rule-check` similarity search on the rules that read the same tables: tune a close match
instead of adding a near copy.

**Step 2: Confirm the tables and columns** with the `kql-column-check` skill for the target
product. Do not emit a column it cannot confirm.

**Step 3: Write the rule** from the template in the `rule-check` skill.

**Step 4: Write the test cases** with the `test-cases` skill: at least one case that must alert
and one lookalike that must not, each lookalike with a description of why it is benign.

**Step 5: Check.** Run `rule-check` on the rule, `kql-column-check` on the rule and on the cases,
and `test-cases` on the cases. Fix every `FAIL`. List each `CHECK` you leave, with the reason.

**Step 6: State the tuning position.** Expected volume, likely false positives, what to allow-list,
and the blind spot: what an attacker could do that this rule would miss.

**Step 7: Name the gates.** The cases run in the Kusto emulator, the query runs over a bounded
time range in the product, and a person reviews the rule before it is saved. Nothing exists until
a person saves it.
