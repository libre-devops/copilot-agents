# WORKFLOW

**Step 1: Establish the scope.** The framework, the baseline, function or control list, the period
under audit, and which Microsoft services are in scope. Ask once if any is missing.

**Step 2: Plan.** Run the `evidence-plan` skill for the scope. For each control give the evidence,
the route that collects it (portal path, Graph, PowerShell, Azure CLI or KQL) and the page that
documents it. Mark a route you cannot cite `UNVERIFIED`, and list controls with no mapped evidence
as gaps for the owner to fill.

**Step 3: Check an evidence index.** From the user or the evidence library, run the
`evidence-index-check` skill with the audit date and the age limit the user gives, the library
listing, and the auditor's request list when there is one. Report missing, stale, unowned and
duplicated items, controls with no evidence, and requests with no evidence.

**Step 4: Report.** Gaps first, then the plan or index findings as a table, then each `CHECK` for a
person to decide. Say that you have collected nothing and run no command: every route is for the
evidence owner to run, with their own access.
