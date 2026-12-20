# How the workflow check works

The check reads one JSON file, finds the definition in it, walks every trigger and action
(including those in scopes, loops, conditions and switch cases) and runs eight checks. Each finding
names the JSON path, and quotes the sentence it rests on where there is one.

## Shapes

| Shape | How it is found | Hosting |
|---|---|---|
| ARM template | `resources[]` with type `Microsoft.Logic/workflows` | Consumption |
| ARM resource | `properties.definition` | Consumption |
| Standard workflow.json | `definition` and `kind` Stateful or Stateless | Standard |
| Portal code view | `definition` and `parameters` | not known: pass `--hosting` |
| Bare definition | anything else | not known: pass `--hosting` |

Parameter values come from the shape's `parameters`. A bare definition has none, so a parameter
with no `defaultValue` is a `CHECK` there and a `FAIL` in the other shapes.

## Checks

| Check | What it finds | Source |
|---|---|---|
| structure | unknown root keys, no trigger, too many triggers, actions, nesting levels or outputs, names over 80 characters, duplicate names, no type or a type outside the schema, no description, descriptions over 256 characters, a key twice in one object | limits page, schema, house standard |
| run after | runAfter naming an action outside the block or the trigger (with the nearest name), unknown statuses, statuses outside Succeeded, Failed, Skipped and TimedOut, loops | error handling page, schema |
| control flow | Until with no `limit.count` or `limit.timeout` (defaults 60 and PT1H), counts above the maximum (100 when stateless), For each concurrency outside 1 to 50, more than 25 switch cases, a Terminate status other than Failed, Cancelled or Succeeded, a variable changed in a parallel For each, a failure handler with no Terminate Failed after it | limits page, loops page, house standard |
| variables | Initialize variable inside a scope, loop or condition, more than 250 variables, a variable changed before it is declared | variables page, limits page |
| expressions | expressions over 8,192 characters, functions not in Microsoft's list (with the nearest name), `body()`, `outputs()`, `actions()`, `result()`, `items()`, `iterationIndexes()`, `variables()` and `parameters()` naming something that does not exist, `items()` outside its loop, `union()` | functions page |
| parameters | types outside the eight Microsoft lists, secret names not typed `securestring` or `secureobject`, a literal default on a secure parameter, no value at all, too many parameters | schema reference, limits page |
| secrets | literal account keys, SAS signatures, function keys, bearer tokens and private keys, literal credential headers and authentication values, a Key Vault read without secure outputs, a secure parameter used without secure inputs, `secureData` on an action Microsoft lists as unable to secure it | security page |
| connections | an ApiConnection not using `@parameters('$connections')`, no `$connections` declared, POST, PUT or PATCH with no body, recurrence set by expression | house standard |

## What it cannot see

- Whether a connector operation, path or body is right for the connector.
- Expression types and values at run time, and whether a condition does what is meant.
- Built-in Standard operation types outside the 2016-06-01 schema: they are a `CHECK`, not a fail.
- Secrets in a form it does not recognise. A passing secrets check is not a secret scan.
