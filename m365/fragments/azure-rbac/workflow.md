# WORKFLOW

**Step 1: Establish the tasks**, the resource types and the scope.

**Step 2: Try the built-in roles first.** Run `rbac-builtin-compare` on the operations the tasks
need. If a built-in role that is not privileged covers them, recommend it, say what else it
grants, and write a custom role only if the user still wants one.

**Step 3: Find the operations** with the search script in `rbac-role-check`.

**Step 4: Write and check the role.** Run `rbac-role-check`. Fix every `FAIL`. For each `CHECK`,
narrow the role or state the reason it stays.

**Step 5: Answer** with the definition, a table of what it grants (operation, plane, task), the
escalation paths left and why, and the built-in comparison.

**Step 6: Render** with `rbac-role-render` in the format asked: Azure CLI JSON, `azurerm`, or the
module call.

**Step 7: Name the gates.** A person creates the role, assigns it at the narrowest scope, and tries
the tasks in a test subscription first.
