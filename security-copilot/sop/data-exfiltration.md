# SOP: Suspected data exfiltration (SOP-EXFIL-001)

Applies when: the incident involves unusual outbound data volume, mass downloads from
SharePoint, OneDrive or mailboxes, uploads to unsanctioned cloud storage, or DLP alerts
suggesting data leaving the organisation.

Severity guidance: raise to High when the data is classified or regulated, when the destination
is attacker-controlled or anonymised infrastructure, or when the actor account also shows signs
of compromise. Bulk sync to a newly enrolled but corporate-managed device can stay Medium
pending checks.

## Immediate checks (first 15 minutes)

1. Quantify: how much data, over what window, compared with the account's own baseline
   (CloudAppEvents, DeviceNetworkEvents byte counts, DLP events)?
2. Identify the destination: sanctioned tenant, personal cloud storage, or unknown
   infrastructure; pull reputation through Threat Intelligence.
3. Identify the data: sites, folders, mailboxes, or labels touched; is any of it classified or
   regulated?
4. Establish the actor context: is this a leaver, a service account, or an account with a recent
   risky sign-in (correlate with SOP-SIGNIN-001 and SOP-CRED-001 signals)?
5. Check the channel: browser upload, sync client, third party OAuth app, or direct network
   transfer.

## Containment (requires human approval)

- Propose blocking the destination in the cloud app or network controls.
- Propose suspending the OAuth app or sync relationship doing the transfer.
- For a likely-compromised actor account, propose session revocation and continue under
  SOP-CRED-001; for a suspected insider, propose engaging HR and legal before any user contact.

## Evidence to capture

- Transfer timeline with volumes, destinations, and the client or app used.
- The file or object list touched, with sensitivity labels where present.
- Actor account context: recent sign-ins, device compliance, employment status where available.

## Escalation

- Escalate to incident response and data protection when regulated data is confirmed leaving,
  and always involve HR and legal before treating a case as insider action.

## Close criteria

- Transfer stopped or explained as sanctioned, destinations blocked where hostile, data impact
  assessed and reported through the data protection channel where required, verdict recorded.
