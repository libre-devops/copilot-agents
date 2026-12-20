# Attack Investigation Agent report, pasted (fictional example)

Illustrative only: the fields Microsoft lists for the report, with made-up values. The real
report's layout may differ.

Verdict: Malicious
Classification: True positive
Determination: Compromised account
Confidence: High

Timeline
- 2026-12-18 09:12 UTC: sign-in for j.doe@example.com from 203.0.113.45
- 2026-12-18 09:20 UTC: inbox rule created
- 2026-12-18 09:31 UTC: 14 outbound messages

Entities: j.doe@example.com, 203.0.113.45

MITRE ATT&CK: T1078 (Valid Accounts), T1564.008 (Email Hiding Rules)

Response: reset the password, revoke sessions, remove the inbox rule.
