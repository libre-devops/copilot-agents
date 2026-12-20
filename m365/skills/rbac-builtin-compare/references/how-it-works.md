# How the comparison works

## Coverage

For each requested string the script asks whether a built-in role grants all of it: one of the
role's `Actions` (or `DataActions`) must match it, wildcards included, and none of the role's
`NotActions` (or `NotDataActions`) may remove any part of it. A requested wildcard is covered only
by a role wildcard at least as wide: `Microsoft.Web/*` covers `Microsoft.Web/sites/*`, and
`Microsoft.Web/sites/read` does not.

The request's own `NotActions` and `NotDataActions` count too. A built-in role's exclusion does not
stop it covering a requested string when the request excludes at least the same: a request of `*`
less Contributor's `NotActions` is covered by Contributor. A request is **exactly** a built-in
role when all four lists match, case ignored; the script then says to assign that role, and says
so for a privileged one too.

Every requested string must be text, at most 1,024 characters, with at most one wildcard; anything
else is a `FAIL`, never passed over.

## Ranking

Roles are ranked by how many requested strings they cover, then non-privileged before privileged,
then by how many operations they grant in total (fewest first). The totals were counted when the
data was built, by expanding each role's wildcards against the operations list and subtracting its
`NotActions`.

A role is **privileged** when it includes an action from the privileged administrator role
definition table: `*`, `*/write`, `*/delete`, or writes and deletes of role assignments, role
definitions and deny assignments.

## A covering set

When more than one string is requested, the script looks for up to three non-privileged built-in
roles that cover everything together, taking at each step the role that covers the most of what
is left and grants the least in total. Two assignments of maintained roles can be better than one
custom role.

## What it cannot see

- Roles in preview that the documentation does not list, and the tenant's existing custom roles.
- Conditions on role assignments (ABAC), which can narrow a built-in role further.
