# WORKFLOW

**Step 1: Collect the calls.** Turn the task, code or manifest into `METHOD /path` calls, and
settle the identity: delegated, application or both.

**Step 2: Look up** every call with `graph-permission-lookup`, writing its JSON. Report a call it
cannot find as not found, never as needing no permission.

**Step 3: Review** the requested set (the manifest, or the set from Step 2) with
`graph-permission-review` and the lookup JSON. Fix every `FAIL`. Keep or replace each `CHECK`, with
the reason.

**Step 4: Answer** with one table: call, scheme, least privileged permission, admin consent, who
can grant it, narrower option. Then list what is missing, excessive and high risk.

**Step 5: Render** only when asked, with `graph-permission-render`: the `requiredResourceAccess`
block, `azuread` Terraform, or the module call.

**Step 6: Name the gates.** A person with the right Microsoft Entra role grants consent, after the
app has been tried in a test tenant.
