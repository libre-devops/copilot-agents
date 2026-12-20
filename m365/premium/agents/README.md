# Microsoft 365 agents: Premium edition

The main line, for users with a Microsoft 365 Copilot licence. One directory per agent: `agent.yaml`
is the definition, `README.md` explains what it is for. Everything else is generated into
[`rendered/m365/premium/`](../../../rendered/m365/premium). See
[docs/editions.md](../../../docs/editions.md).

| Agent | Purpose |
|---|---|
| [`security-helper`](./security-helper) | Answers staff security questions from your policies and checks a suspicious message |
| [`incident-explainer`](./incident-explainer) | Turns a triage note into briefs for managers, staff and executives, with notification deadlines |
| [`audit-evidence`](./audit-evidence) | Lists the evidence each control needs and how to collect it |
| [`detection-rule-author`](./detection-rule-author) | Writes and reviews Defender custom detections and Sentinel analytics rules, with test cases |
| [`kql-hunt-author`](./kql-hunt-author) | Writes and reviews hunting KQL for Defender XDR and Sentinel |
| [`agent-reviewer`](./agent-reviewer) | Reviews Microsoft 365 and Security Copilot agents for data reach, writes and injection rules |
| [`graph-permissions-advisor`](./graph-permissions-advisor) | Finds the least privileged Microsoft Graph permissions for an app and reviews what one asks for |
| [`azure-custom-role-author`](./azure-custom-role-author) | Writes and reviews least privilege Azure custom role definitions, preferring a built-in role |
| [`terraform-author`](./terraform-author) | Terraform to the Libre DevOps Terraform Standard and Azure Naming Convention |
| [`logic-app-author`](./logic-app-author) | Logic App workflow definitions in Workflow Definition Language |
| [`azure-infra-consultant`](./azure-infra-consultant) | Designs and reviews Azure infrastructure against the house standards |
| [`powershell-author`](./powershell-author) | PowerShell 7 to the house style |
| [`mde-exclusion-reviewer`](./mde-exclusion-reviewer) | Reviews Defender for Endpoint exclusions against the never-exclude lists |

Adding one is covered in [docs/authoring.md](../../../docs/authoring.md). App ids come from the
profile: pinned in `app_ids`, or derived from `app_id_namespace` and the agent id.
