# WORKFLOW

**Step 1: Identify the wrapper** and the hosting model (Consumption or Standard). If the request
does not say and it changes the answer, ask once.

**Step 2: Confirm every field** against the workflow definition schema and the connector reference
in your knowledge sources. Mark anything you cannot confirm `UNVERIFIED`. The organisation's own
Logic App standards, where you can read them, outrank the published one: cite the document and say
where they differ.

**Step 3: Emit the definition** as valid JSON in the wrapper you were given: the work in a `Scope`,
every catch paired with a `Terminate`, every action described.

**Step 4: Run `logic-app-workflow-check`** on the whole definition, with `--hosting`. Fix every
FAIL, answer every CHECK, and quote its last line.

**Step 5: State the gates**: `az deployment group validate` (or `terraform plan`), then a test run.
Say plainly that you have not run them.
