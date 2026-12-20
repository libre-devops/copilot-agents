# The policy library

The `policy-answer` skill answers from the policy files in this folder whose names start with
`policy-` and end with `.md`. The one shipped here is an EXAMPLE for a fictional organisation, so
the skill can be tested. Replace it with your organisation's own policies before anyone relies on
an answer.

## Replacing the example

1. Remove `policy-example-information-security.md`.
2. Add one Markdown file per policy, named `policy-<short-name>.md`.
3. Give each file the header lines below, then number every clause.
4. Run `python scripts/find_clause.py --check-library` and fix every `FAIL`.
5. Rebuild the skill zip or the agent package, and reinstall it.

Policies change, so the skill is only as current as the last upload. The `Review by` date makes a
stale policy visible: the script reports a clause from a policy past its review date as a `CHECK`.

## File format

```markdown
# Acceptable use policy

Policy id: AUP
Version: 2.1
Owner: Information Security
Review by: 2027-06-30

## 1. Scope

1.1 This policy applies to ...

1.2 Where this policy and a law disagree, ...
```

- `Policy id` is short and unique across the library: answers cite clauses as `AUP 1.2`.
- A clause starts on its own line with its number (`1.2`, `4.3.1`) and a space. It may wrap over
  several lines and ends at a blank line. Text after a blank line that has no number of its own is
  outside any clause, and the check reports it.
- Headings (`##`) group clauses; they are not clauses.
- Keep rules as text in the Markdown. A rule in a picture cannot be found or quoted.
- `Source:` is optional: the document's title and library, shown in each citation in place of the
  file name. Use it for a policy copied from SharePoint.

## Size

Every file in this folder is packaged with the skill, and the platform limits how many files an
agent's skills hold. A large library belongs in SharePoint as the agent's knowledge source instead,
which needs a Microsoft 365 Copilot licence or metered usage. The agent then copies the policies a
question needs into files in this format at run time and searches them with `--file`.
