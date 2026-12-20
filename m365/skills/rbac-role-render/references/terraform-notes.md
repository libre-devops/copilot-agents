# Terraform notes

## azurerm_role_definition

From the azurerm provider documentation (version 5.16.0):

- `scope` is required. Use the first entry of `assignable_scopes`. Changing it forces a new role.
- `role_definition_id` is optional; one is generated when it is left out. Changing it forces a
  new role.
- `permissions` holds `actions`, `not_actions`, `data_actions` and `not_data_actions`.
- `assignable_scopes` lists the scopes the role can be assigned at.

The renderer pins `azurerm` to `>= 5.0.0, < 6.0.0` and Terraform to `>= 1.9.0, < 2.0.0`.

## The custom roles module

The module takes a `roles` list. Each role has `role_definition_name`,
`role_definition_description`, `role_definition_scope`, `role_definition_assignable_scopes` and
`role_definition_permissions` (a list of `actions`, `not_actions`, `data_actions` and
`not_data_actions`). `create_role` creates the definitions; `assign_role` also assigns them and
then needs the `role_assignment_*` fields. The renderer sets `create_role = true` and
`assign_role = false`: assigning a role is a separate decision, made per principal and scope.

The module source and version come from the agent's instructions.

## Azure CLI

`az role definition create --role-definition @role.json` takes the JSON the `cli` format writes.
To change a role later, retrieve it with `az role definition list`, edit it, and save it with
`az role definition update --role-definition <file>`.
