# Building the workflow rules

`build_workflow_rules.py` writes `references/workflow-rules.json`. It needs network access; the
skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_workflow_rules.py    # from the skill folder
```

| Read from | What it gives | Licence |
|---|---|---|
| `schema/workflowdefinition.annotated.schema.json` in libre-devops/terraform-azapi-logic-app-workflow | operation types, run-after statuses, root keys | MIT |
| `articles/logic-apps/logic-apps-limits-and-config.md` in MicrosoftDocs/azure-docs | the limits, each with its table row | CC BY 4.0 |
| `expression-functions-reference.md` | the function names | CC BY 4.0 |
| `workflow-definition-language-schema.md` | the parameter types | CC BY 4.0 |
| `set-up-security-permissions.md` | the actions that cannot secure inputs or outputs | CC BY 4.0 |
| `logic-apps-workflow-actions-triggers.md`, `error-exception-handling.md`, `logic-apps-control-flow-loops.md`, `logic-apps-create-variables-store-values.md` | the sentences behind the run-time rules | CC BY 4.0 |
| `content/docs/documents/azure-logic-app-standards.mdx` in libre-devops/libredevops-dot-org | the sentences behind the house rules | MIT |

Every limit is read from its table row, and every quoted sentence is checked to be on its page.
The build stops when a row, the secure inputs table or a sentence has gone, or fewer than 120
functions are found. Review the diff before committing.

Last run: 20 December 2026. 39 operation types, 135 functions, 18 limits, 13 quoted sentences.
