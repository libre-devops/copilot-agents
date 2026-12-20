# Incident brief: a staff email account was taken over

Incident or case: Incident 4821 (incident case 4821)
Severity: High
Written by: Priya Shah, analyst, from the triage note and the Attack Investigation Agent report

## What happened

On 18 December 2026 at 09:12 UTC someone signed in to j.doe@example.com from an unfamiliar address,
set up a rule to hide replies, and sent 14 messages to external addresses. We have locked them out.

## What we know

- The sign-in came from 203.0.113.45 and passed MFA on the user's registered phone.
- An inbox rule hid mail about invoices; it has been removed.
- 14 messages went to external addresses at 09:31 UTC.

## What we do not know yet

- Whether any of the 14 recipients acted on the messages.
- How the password was obtained.
- Whether any data was taken.

## What we are doing

- Priya Shah reset the password, revoked sessions and removed the rule at 10:05 UTC.
- The SOC is checking the 14 recipients.

## What we need from you

- Nothing at this time. We will tell you if a recipient acted on a message.

## Who reached each conclusion

| Conclusion | Reached by | Where it is recorded |
|---|---|---|
| The first alert is a true positive | Microsoft Perception Triage Agent | The alert, in the Defender queue |
| Compromised account, high confidence (T1078, T1564.008) | Microsoft Perception Attack Investigation Agent | The Perception session report |
| Account compromise through a phishing sign-in | Priya Shah, analyst | The triage note |
