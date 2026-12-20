# SOP library

Standard operating procedures, one per incident type, written for analysts and for the
`detection-triage` agent. The agent's manifest includes these files at render time, classifies each
incident against the `Applies when` lines, and cites the SOP id and step number behind every action
it proposes.

They are generic on purpose. Replace or extend them with your own procedures: the agent quotes
whatever this folder holds.

## Structure

Every SOP has the same skeleton, because the agent's instructions promise the analyst that
structure:

```markdown
# SOP: <plain name> (SOP-<AREA>-<NNN>)
Applies when: <one line the classifier matches on>
Severity guidance: <when to raise or lower>
## Immediate checks (first 15 minutes)
## Containment (requires human approval)
## Evidence to capture
## Escalation
## Close criteria
```

Rules (`just sca-lint` checks them):

- The title carries a unique id in a known area (`CRED`, `DEFAULT`, `EXFIL`, `MAL`, `PHISH`,
  `SIGNIN`). A new area is added to `tools/sca/sops.py` in the same change as its first SOP.
- The five sections appear in the order above.
- Each SOP stays under 90 lines, and the whole library under 60,000 characters: it is included in
  one template, which the platform caps at 80,000.
- No `{{` anywhere: the renderer and Security Copilot both read it as a placeholder.
- No em or en dashes.
- Containment is always a proposal for a human to approve, never an action the agent takes. The
  agents are read-only.
- `default.md` is the fallback for incidents that match nothing else. Keep it generic.

## Files

| SOP id | File | Covers |
|---|---|---|
| SOP-PHISH-001 | `phishing.md` | Phishing email, malicious URL or attachment |
| SOP-CRED-001 | `credential-compromise.md` | Password spray, brute force, credential stuffing, confirmed credential theft |
| SOP-MAL-001 | `malware.md` | Malware, ransomware precursors, suspicious binaries or scripts |
| SOP-SIGNIN-001 | `risky-signin.md` | Risky or impossible-travel sign-ins, MFA fatigue, token anomalies |
| SOP-EXFIL-001 | `data-exfiltration.md` | Unusual outbound transfer, cloud storage abuse, mass download |
| SOP-DEFAULT-000 | `default.md` | Anything that matches no other SOP |

To add one: copy the skeleton, take the next free id in its area, keep the `Applies when` line
short and specific (it is the classifier's main signal), then render the agents again.
