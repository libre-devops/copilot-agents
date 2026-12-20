# Security Policy

## Supported Versions

Only the latest release, and `main`, receive security updates. Fixes land on `main` and go out in
the next release.

## Scope

This repository holds agent definitions and the tooling that renders, checks and packages them. The
tooling runs on your own machine or in CI, offline: it never signs in to a tenant and calls no
Libre DevOps service. The agents run inside your Microsoft 365 or Security Copilot tenant, under
the identity and permissions you give them.

In scope:

- **Agent instructions and guardrails**: any way for content an agent retrieves (an alert, an
  incident, a ticket, a web page, a knowledge file, a pasted message) to make it act on an
  embedded instruction, reach data outside what its manifest declares, or leave the
  organisation through a URL, an action or a skill script.
- **Read-only Security Copilot agents**: any way for one to change a tenant, call a write API, or run
  a Logic App.
- **Skill scripts** (`m365/skills/*/scripts/`): any way for input to run code, read files outside
  the skill, or reach the network.
- **Packaging**: a package that holds a file its manifest does not reference, a hidden file, a
  skill's `tests/` or `extract/`, or anything from a profile other than the one packaged.
- **Profiles and rebranding**: any way for an untracked profile, internal knowledge in
  `m365/knowledge/local/`, or a tenant value to reach a commit, a rendered file or a release.
- **The workflows** in `.github/workflows/`: their permissions, the SHA-pinned actions, the
  checksum-pinned actionlint and gitleaks downloads, and the release job, which has write access
  (releases, attestations).
- Dependency issues that affect this repository and do not already have a public advisory.

Out of scope:

- What the model does with a well-formed agent beyond the guardrails above: Microsoft runs the
  model and its safety systems. Report those to Microsoft.
- What the identity you assign can read. The agents use its permissions and cannot grant more.
- Vulnerabilities in Microsoft 365 Copilot, Security Copilot, Defender or Sentinel themselves:
  report them through the [Microsoft Security Response Center](https://msrc.microsoft.com/report).
- Third-party dependency vulnerabilities that already have a public advisory.

## Reporting a Vulnerability

Report privately using GitHub's private vulnerability reporting:

**https://github.com/libre-devops/copilot-agents/security/advisories/new**

Do **not** open a public issue for an undisclosed vulnerability, and never include a real tenant
id, user name, incident or alert content in a report. Use placeholders.

Please include:

- The affected agent, skill or tool, and the version or commit.
- Reproduction steps (for a guardrail, the content that got through).
- The impact you believe it has.
- Any suggested remediation, if you have one.

## What to Expect

- Acknowledgement of receipt within **3 business days**.
- An initial triage decision within **7 business days**.

If the report is accepted, we will develop a fix and coordinate disclosure timing with you once a
release is out. If it is declined, we will tell you why: for example, not reproducible, out of
scope as described above, or already publicly known.

Please hold off on public disclosure until remediation is complete. This is a volunteer-maintained
project, so please be reasonable about timelines.

Published advisories:
**https://github.com/libre-devops/copilot-agents/security/advisories**
