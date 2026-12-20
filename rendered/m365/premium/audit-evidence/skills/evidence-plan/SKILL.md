---
name: evidence-plan
description: >-
  Plans the audit evidence a NIST SP 800-53 Rev 5 baseline, a NIST CSF 2.0 function or a list of
  controls needs from Microsoft 365, Entra, Defender, Purview and Azure: what to collect, the Graph,
  PowerShell, Azure CLI, KQL or portal route that collects it, and the page that documents it. Use
  when asked to plan an audit, prepare an evidence pack, say what evidence a control needs, or
  start an evidence index. Works from NIST's own control lists. It never says a control is met.
  Skill version 1.1.
license: MIT; data public domain (NIST), see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Evidence plan

Turns a framework and a scope into a list of evidence items, each with the command, query or
portal path that collects it and the Microsoft page that documents it. The control lists are
NIST's own (public domain). The evidence map is this skill's own, for a focused set of controls:
account management, least privilege, authentication, audit logging and review, configuration and
inventory, monitoring, incident handling, backup, vulnerability scanning and flaw remediation.
Controls outside the map are listed, to plan by hand. The plan says where evidence lives; whether
the evidence shows a control operating is the assessor's judgement.

## Files

| File | What it is |
|---|---|
| `scripts/plan.py` | Resolves the scope and prints the plan. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:`. `--csv` writes the plan as an evidence index |
| `scripts/yamlish.py` | Reads YAML with the standard library; used by the plan |
| `references/controls.json` | NIST SP 800-53 Rev 5 (with LOW, MODERATE, HIGH baselines) and CSF 2.0, with sources, sha256 and read date |
| `references/evidence-map.yaml` | Controls to evidence items, each with its source page and the date the page last showed the command or table |
| `references/framework-notes.md` | What the data holds, what it leaves out (ISO 27001, SOC 2, CIS) and why, and how to read a plan |
| `references/bad-evidence-map.yaml` | A map with the mistakes the plan rejects |
| `references/sources.md` | Where each reference and asset file comes from, its licence, read date and sha256 |

## Steps

1. **Settle the scope.** Ask which framework and scope apply if the request does not say: an SP
   800-53 baseline (`low`, `moderate`, `high`), a CSF 2.0 function (`Govern`, `Identify`, `Protect`,
   `Detect`, `Respond`, `Recover`), or a list of control ids. For ISO 27001, SOC 2 or CIS, ask for the
   SP 800-53 controls the organisation maps them to; do not quote those frameworks.
2. **Run the plan.** `python scripts/plan.py --framework 800-53 --baseline moderate`, or
   `--framework csf --function Protect`, or `--control AC-2 IA-2`. Add `--csv plan.csv` when the
   user wants an index to fill in.
3. **Write the plan.** One table per family or category: control, evidence item, how to collect it
   (the exact command or query from the output), the source page, and who should own it. Keep each
   command as the script printed it. Mark any `UNVERIFIED` item as such.
4. **Name the gaps.** List the controls the output says have no mapped evidence, and for each
   suggest evidence from the control text, marked as your suggestion and `UNVERIFIED`.
5. **Hand over.** Give the CSV if one was written, list the assumptions you made (tenant products,
   licences, the period), and say the next step: collect, fill in owner, location and date, then
   check the index with the `evidence-index-check` skill.

## Reading the output

- `FAIL`: an unknown or withdrawn control id, a scope that does not fit the framework, or a broken
  evidence map. Fix it before planning.
- `CHECK`: a judgement for a person: controls with no mapped evidence, organisation records no tool
  can collect, items not verified at their source.
- `INFO`: the plan rows, the framework version and the read date.
- `Passes:` the checks that found nothing. It never means a control is met.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a control is met, compliant or passed. Say what evidence exists and where.
- Do not quote ISO/IEC 27001, SOC 2 or CIS Controls text. Refer to their controls by id only.
- Do not invent a command, cmdlet, Graph path or table. Use the plan's rows; anything else is your
  suggestion and is marked `UNVERIFIED`.
- Do not run or claim to have run a command. Name who runs it and with which permissions.
