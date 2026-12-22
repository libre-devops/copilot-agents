# Promptbooks

One YAML file per promptbook: a fixed series of prompts an analyst runs by hand, with inputs. The
repository's own format, because Security Copilot has no file format or import for a promptbook.
`uv run just sca-render <profile>` turns each into a paste guide, `promptbooks/<id>.md`.

| Promptbook | Inputs | Use it for |
|---|---|---|
| `incident-first-look` | incident number | The first ten minutes on a Defender XDR incident |
| `account-compromise-check` | account, period | Whether an account is compromised, after the credential and sign-in SOPs |
| `phishing-report-check` | sender, subject, period | A reported email: delivery, reach, clicks and reputation |

Microsoft ships its own for script analysis, threat actors and vulnerabilities, so there are none
here. Use an agent when the work is triggered or needs tested KQL; use a promptbook when a person
starts it and reads each answer.

To write one, see "Security Copilot promptbooks" in [docs/authoring.md](../../docs/authoring.md).
To install one, see [docs/security-copilot.md](../../docs/security-copilot.md#promptbooks).
