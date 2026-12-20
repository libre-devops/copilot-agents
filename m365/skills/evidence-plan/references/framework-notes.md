# Frameworks and how the plan uses them

## What is here

| Framework | Data | Source and licence |
|---|---|---|
| NIST SP 800-53 Rev 5 | Every control and enhancement: id, title, family, withdrawn or not, LOW, MODERATE and HIGH baselines; statement text for base controls, shortened past 700 characters | NIST OSCAL content, public domain |
| NIST CSF 2.0 | Every subcategory: function, category, statement, withdrawn or not, and the SP 800-53 families NIST lists as informative references | NIST OSCAL content and the CPRT export, public domain |

`controls.json` records the read date, each source URL and the sha256 of what was read.

## What is not here, and why

ISO/IEC 27001, SOC 2 and the CIS Controls are not reproduced: their text is not licensed for it.
For those, work from the organisation's own licensed copy and refer to a control by its id and a
paraphrase only. NIST publishes its own mappings from other frameworks to SP 800-53; use the
mapped SP 800-53 controls with this plan.

## The evidence map

`evidence-map.yaml` is written for this skill, not by NIST or Microsoft. For each SP 800-53
control it covers, it names the Microsoft 365, Entra, Defender, Purview or Azure evidence, how to
collect it, and the page that documents the command or table. Each item records the date its
page last showed the named command or table (`verified`), or `UNVERIFIED`.

| Controls covered | Area |
|---|---|
| AC-2, AC-6 | Account management, least privilege |
| IA-2, IA-5 | Authentication |
| AU-2, AU-6, AU-11 | Audit logging, review, retention |
| CM-6, CM-8 | Configuration, inventory |
| SI-4, SI-2, RA-5 | Monitoring, flaw remediation, vulnerability scanning |
| IR-4, IR-6 | Incident handling and reporting |
| CP-9 | Backup |

The CSF subcategories listed against each control are this map's own judgement; NIST's references
are at family level. Controls outside the map are listed as having no mapped evidence, to plan by
hand from the control text.

## Reading a plan

- Evidence shows that something exists or happened in the period. Whether it shows the control
  operating is the assessor's judgement, never the plan's.
- Commands need permissions and licences that differ by tenant. The cited page states them; name
  them to the person who runs the command.
- `record` items are documents the organisation keeps: a procedure, a plan, a test record. No
  Microsoft tool collects them.
