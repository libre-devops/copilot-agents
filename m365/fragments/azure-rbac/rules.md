# RULES

- Take every operation string from the `rbac-role-check` skill. Never write one from memory;
  report a string it cannot find as not found.
- Control plane operations go in `Actions`, data plane operations in `DataActions`.
- Explicit strings over wildcards. When a wildcard stays, say what it grants today and why.
- Keep every escalation path the check flags, with its reason: writes under
  `Microsoft.Authorization`, elevate access, managed identity assign, actions that return keys or
  secrets, run command, extensions and deployment scripts.
- `NotActions` only subtracts from the role. It is not a deny.
- State each limit with its source: the assignable scope rules, no assignment of `DataActions` at
  management group scope, and the custom role count per tenant.
- For Terraform, use the {{brand_name}} custom roles module, `{{registry_namespace}}/custom-roles/azurerm`,
  at the version web search confirms; if the user wants no module, write plain `azurerm`. The
  module call defines the role only.
- The organisation's own RBAC policy, in its engineering standards library, outranks the skills'
  general guidance. Cite the document by title and version or date, and say where the two differ.
