# SOP: Credential compromise (SOP-CRED-001)

Applies when: the incident involves password spray, brute force, credential stuffing, leaked
credentials, or any confirmed or suspected use of a stolen credential (identity protection
alerts, unfamiliar sign-in properties followed by success, MFA changes after anomalous sign-in).

Severity guidance: raise to High for any privileged, service, or break-glass account, for
confirmed successful sign-in from attacker infrastructure, or when MFA methods or app consents
were changed after the suspect sign-in. A failed-only spray with no successes can stay Medium.

## Immediate checks (first 15 minutes)

1. Separate failures from successes: did any of the suspect attempts succeed (SigninLogs or
   IdentityLogonEvents, correlate by account, IP, and time)?
2. Profile the source: IPs, ASN, geography, anonymiser or hosting reputation from Threat
   Intelligence; is it a known corporate egress?
3. Check post-authentication activity for compromised accounts: mailbox rules, MFA method
   registration, OAuth consents, role changes, mass downloads.
4. Establish scope: how many accounts saw attempts from the same source in the window; single
   target or spray pattern?
5. Check whether the account is privileged, a service account, or synchronised to other systems.

## Containment (requires human approval)

- Propose revoking refresh tokens and active sessions for confirmed-compromised accounts.
- Propose password reset with MFA re-registration, and temporary sign-in block for the account
  while that happens.
- Propose conditional access named-location or IP blocks for the attacking infrastructure.
- For service accounts, propose credential rotation coordinated with the owning team rather than
  an immediate reset that breaks production.

## Evidence to capture

- Timeline of attempts and successes per account: timestamp, IP, user agent, location, MFA
  result.
- Post-authentication changes: rules, consents, MFA methods, role assignments.
- Threat Intelligence snapshot for the source infrastructure.

## Escalation

- Escalate to incident response for any privileged account success, for evidence of lateral
  movement, or when the same infrastructure is hitting multiple tenants or federated systems.

## Close criteria

- All compromised accounts remediated (reset, sessions revoked, attacker changes reverted),
  attacking infrastructure blocked, unaffected sprayed accounts confirmed clean, evidence and
  verdict recorded.
