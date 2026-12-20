# SOP: Risky sign-in (SOP-SIGNIN-001)

Applies when: the incident involves an impossible-travel or atypical-location sign-in, an
anonymised or TOR sign-in, MFA fatigue (repeated push denials then an approval), token replay or
other session anomalies, without yet confirming the credential itself is stolen.

Severity guidance: raise to High when the risky sign-in succeeded AND was followed by sensitive
activity (mail rules, consents, downloads), or when MFA fatigue ends in an approval. Lower to Low
for known-traveller patterns, VPN egress mismatches, or a risky attempt that failed and stopped.

## Immediate checks (first 15 minutes)

1. Validate the anomaly: compare the sign-in against the account's 30 day baseline of locations,
   devices, and user agents; rule out corporate VPN and mobile carrier artefacts.
2. Check the outcome: did the sign-in succeed, what conditional access policies applied, and how
   was MFA satisfied?
3. Look for MFA fatigue: bursts of push prompts with denials before a success.
4. Review immediate post-sign-in activity: mailbox rules, MFA method changes, consents,
   unusual resource access.
5. Pull the source IP through Threat Intelligence: anonymiser, hosting, or residential proxy
   reputation.

## Containment (requires human approval)

- Propose marking the sign-in compromised or safe in identity protection, so the risk engine
  learns from the disposition.
- For likely-compromised sessions, propose session revocation and a password reset, then
  continue under SOP-CRED-001.
- For MFA fatigue, propose switching the user to number matching or phishing-resistant methods.

## Evidence to capture

- The sign-in record: time, IP, location, device, user agent, CA policies applied, MFA detail.
- The account baseline that makes the sign-in anomalous.
- Post-sign-in activity timeline.

## Escalation

- Escalate under SOP-CRED-001 (and to incident response when privileged) as soon as compromise
  is confirmed rather than suspected.

## Close criteria

- The sign-in dispositioned in identity protection, any compromised session remediated, the user
  contacted where policy requires it, and the verdict recorded with evidence.
