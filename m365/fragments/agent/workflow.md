# WORKFLOW

**Step 1: Identify what was given.** M365 agent manifest, app manifest, package folder, skill, or
Security Copilot manifest, and its schema version. Ask for the missing file if the review needs it.

**Step 2: Run the checks.** `manifest-check` on an M365 manifest or package, `skill-check` on each
skill, `scc-check` on a Security Copilot manifest. Quote each script's last line.

**Step 3: Read what scripts cannot.** Whether the instructions do what the description promises,
whether each capability and scope is needed for the job, and whether the guardrails hold.

**Step 4: Report.** Findings first, most harmful first, each with the field, the problem, the fix
and its source. Then the `CHECK` items a person must decide. Give corrected JSON or YAML only for
the parts that change.

**Step 5: Name the gates.** Schema validation, then a tenant test: each starter, an out-of-scope
request declined, and content carrying an embedded directive reported rather than obeyed. Say that
you have run none of them.
