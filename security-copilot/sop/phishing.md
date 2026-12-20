# SOP: Phishing email or malicious URL (SOP-PHISH-001)

Applies when: the incident involves a reported or detected phishing email, a malicious or
suspicious URL click, or a malicious attachment (Defender for Office alerts, user reports,
UrlClickEvents detections).

Severity guidance: raise to High when a click or attachment execution is confirmed, when the
target is a privileged or executive account, or when credentials were submitted. Lower to Low
when the message was blocked before delivery and no user interacted with it.

## Immediate checks (first 15 minutes)

1. Confirm delivery: was the message delivered, junked, or blocked (EmailEvents,
   EmailPostDeliveryEvents)?
2. Establish blast radius: how many recipients received the same message or clicked the same URL
   (UrlClickEvents, EmailUrlInfo)?
3. Check interaction: clicks, attachment opens, credential submission pages
   (UrlClickEvents.ActionType, browser telemetry where present).
4. Pull URL and sender reputation from Microsoft Threat Intelligence; note registration age and
   hosting of the sending and landing domains.
5. Check whether the sender is a compromised internal account (unusual send patterns from an
   internal mailbox means switch to SOP-CRED-001 as well).

## Containment (requires human approval)

- Propose soft delete or quarantine of the message across all recipient mailboxes.
- Propose blocking the URL and sender domain via the tenant allow/block list.
- If credentials were submitted, propose password reset and session revocation for affected
  users, and continue under SOP-CRED-001.

## Evidence to capture

- Message id, sender, subject, received time, recipient list, verdicts at delivery time.
- Full URL chain including redirects, and the Threat Intelligence reputation snapshot.
- Which users clicked, when, from which device and network.

## Escalation

- Escalate to incident response when credential submission by a privileged account is confirmed,
  when more than a handful of users interacted, or when the campaign is still landing in
  mailboxes after blocking.

## Close criteria

- Message removed or confirmed blocked for all recipients, indicators blocked, affected users
  handled under SOP-CRED-001 where needed, and the verdict recorded with evidence.
