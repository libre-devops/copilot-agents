---
name: rule-check
description: >-
  Checks a detection rule file before anyone saves or deploys it: a Microsoft Defender XDR custom
  detection in the xdr-detections YAML layout, a Microsoft Sentinel analytics rule template in the
  Azure-Sentinel YAML layout, or an ARM template of Sentinel alert rules. Catches wrong keys and
  values, schedules outside the limits, Continuous (NRT) queries Defender will not run, entity
  mappings and custom details the query does not return, and techniques without their tactic.
  Use when writing, converting, reviewing or tuning an analytics rule or custom detection, or
  turning a suggested detection into a rule, and to find existing rules in the organisation's
  repository that already detect the same thing. Skill version 1.1.
license: MIT; data MIT (xdr-detections, Azure-Sentinel, azure-rest-api-specs) and facts from Microsoft Learn, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Rule check

Checks one rule file against the schemas and limits Microsoft and the xdr-detections repository
publish, read into `references/` on the date each file records. It reads the rule and its query
as text: it cannot say whether the query parses, whether a column exists in the table (that is
`kql-column-check`), or whether the rule finds what it should (that is the test cases).

## Files

| File | What it is |
|---|---|
| `references/sources.md` | Where each reference and asset came from, its licence, date and sha256 |
| `scripts/check_rule.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/find_similar.py` | Scores a new rule against existing rules on tables, filter values, filtered columns and techniques |
| `scripts/schema_lite.py` | Checks data against a JSON Schema with the standard library |
| `scripts/yamlish.py` | Reads YAML with the standard library |
| `references/how-it-works.md` | The three layouts, every check, its source, and what the check cannot see |
| `references/xdr-custom-detection.schema.json`, `references/xdr-rule-metadata.schema.json` | The Defender rule and metadata schemas (xdr-detections layout) |
| `references/defender-custom-detection.json` | Defender lookbacks, Continuous (NRT) tables and rules, recommended columns |
| `references/sentinel-template-rules.json` | Sentinel template properties, limits, enums, entity identifiers and the ATT&CK map |
| `references/sentinel-arm-rules.json` | Sentinel alert rule properties from the REST API specification |
| `references/sentinel-limits.json` | Sentinel query and schedule limits, each with its link |
| `references/good-*.yaml`, `references/good-sentinel-arm.json` | One passing rule per layout |
| `references/bad-*.yaml`, `references/bad-sentinel-arm.json` | One rule per layout with the mistakes the check catches |
| `assets/xdr-rule.yaml`, `assets/sentinel-rule.yaml` | Starting templates for a new rule |

## Steps

1. **Look for an existing rule.** When the organisation's rule repository or detection standards
   are available, save the existing rules near the new one (the same tables, or the same technique)
   as files and run `python scripts/find_similar.py <new rule> <files or folder>`. Read every
   `CHECK` match: tune that rule instead of adding a near copy, or say why the new rule differs.
   Cite each rule by its name and location.
2. **Pick the layout.** Defender XDR custom detection as code (`xdr`), Sentinel template YAML
   (`sentinel-yaml`) or ARM (`sentinel-arm`). If the request does not say, ask where the rule will
   live. Start from the template in `assets/` or the good example in `references/`.
3. **Write the rule.** Take keys, enums and limits from the reference files, not from memory. Map
   only columns the query returns.
4. **Run the check.** `python scripts/check_rule.py <file>`; add `--format` if the layout is
   guessed wrong.
5. **Fix every FAIL.** Then read each `CHECK` and either change the rule or say why it stands.
6. **Check the columns and write the tests.** Run `kql-column-check` on the same file, and write
   test cases with `test-cases`: at least one case that fires and one lookalike that must not.
7. **Report.** Give the rule, the test cases and the check's last line. List anything left as
   `CHECK` as `UNVERIFIED`. Name the gates a person runs: the tests in the Kusto emulator, the
   query over a bounded time range in the product, and review before the rule is saved.

## Reading the output

- `FAIL`: the platform or the repository would refuse the rule, or the rule cannot work as written.
- `CHECK`: allowed, but likely wrong or unconfirmed: a person decides.
- `INFO`: the layout, the tables read, the schedule and the source version.
- `Passes:` the checks that found nothing. A pass means the file is well formed, not that the
  rule detects anything.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a rule was saved, deployed, enabled or tested. Nothing here talks to a tenant.
- Do not invent a property, enum value or limit missing from the references: mark it `UNVERIFIED`.
- Do not drop a test case or loosen a rule to make the check pass.
- Do not treat a `CHECK` as a pass.
- Do not take a low similarity score as proof that no rule covers the behaviour: it compares text.
