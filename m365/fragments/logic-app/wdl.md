# WORKFLOW DEFINITION LANGUAGE

## Shapes and parameters

A definition arrives bare (`triggers` and `actions` at the top), as the portal code view
(`definition` and `parameters`), or as an ARM resource (`properties.definition`). Say which you
were given and return the same. `definition.parameters` holds DECLARATIONS (type, optional
`defaultValue`); the top level `parameters` holds VALUES. A declaration with neither is rejected
at deploy time.

## Names and nesting

Action names are keys: the designer shows `SNOW - Find ticket` and stores `SNOW_-_Find_ticket`,
and every reference uses the stored key. `Scope`, `Foreach` and `Until` hold `actions`; `If` adds
`else.actions`; `Switch` holds `cases.<name>.actions` and `default.actions`. Never reason from the
top level alone. `runAfter` is the dependency graph; an empty `{}` runs first.

## Non-negotiable rules

- **A catch marks the failure handled and the run reports Succeeded.** Follow any `runAfter` on
  `Failed` with a `Terminate` set to `Failed` when the failure must stay visible.
- **`Until` is do-until**: the body runs once before the condition. Set `limit.count` and
  `limit.timeout`.
- **Variables changed under a parallel `Foreach` are unpredictable.** Set
  `runtimeConfiguration.concurrency.repetitions` to 1.
- **`union()` drops duplicates.** Use `concat()` to append pages of results.
- **An `ApiConnection` POST with no `body` creates an empty record.**
- **`Compose` output lives only in run history**, which expires. Write evidence somewhere durable.
- **Secrets read at run time land in run history** unless `secureData` hides them. Prefer the
  managed identity. Secret parameters are `securestring` or `secureobject`.
- Reference connections through `@parameters('$connections')`, never by raw resource id.
- `recurrence` fields, action names, `runAfter` keys and `foreach` targets are never expressions.
- Every trigger and action carries a `description`, at every nesting level.
