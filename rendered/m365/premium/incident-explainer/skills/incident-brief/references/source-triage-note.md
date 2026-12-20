# Triage note (fictional example)

Incident 4821, incident case 4821 in the Defender queue. Severity: High. Owner: Priya Shah (analyst).

- 2026-12-18 09:12 UTC: j.doe@example.com signed in from 203.0.113.45, an address not seen for this
  user before. MFA was approved from the user's registered phone.
- 2026-12-18 09:20 UTC: a new inbox rule moved mail containing "invoice" to RSS Feeds.
- 2026-12-18 09:31 UTC: 14 messages were sent from the mailbox to external addresses.
- The Triage Agent classified the first alert as a True Positive.
- Priya Shah reset the password and revoked sessions at 10:05 UTC, and removed the inbox rule.

Open questions: whether any of the 14 recipients acted on the messages; how the credentials were
obtained.

Verdict (Priya Shah, analyst): account compromise through a phishing sign-in. Not yet known whether
data was taken.
