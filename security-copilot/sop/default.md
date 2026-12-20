# SOP: Default triage (SOP-DEFAULT-000)

Applies when: the incident matches no other SOP in the library.

Severity guidance: keep the assigned severity unless the evidence clearly contradicts it, and
say so explicitly when it does.

## Immediate checks (first 15 minutes)

1. Read every alert behind the incident; identify the products and detection logic involved.
2. List the entities (accounts, hosts, IPs, URLs, files) and how they connect across alerts.
3. Establish the timeline: first activity, detection time, and whether activity is ongoing.
4. Pull reputation for external indicators through Threat Intelligence.
5. Look for the nearest matching SOP by behaviour (identity, endpoint, email, data movement) and
   borrow its checks where they apply, citing which SOP the check came from.
6. If the incident record itself is incomplete (empty status, description or portal link) or its
   alerts no longer resolve, treat it as likely deleted or not yet synced: record which fields
   were missing and stop with verdict DATA UNAVAILABLE rather than guessing.

## Containment (requires human approval)

- Propose only reversible, narrowly scoped actions, and only when the evidence supports active
  harm; otherwise recommend monitoring and escalate for a human decision.

## Evidence to capture

- The alert list with detection sources, the entity map, the timeline, and all indicator
  reputation snapshots.

## Escalation

- Escalate to a senior analyst whenever the incident stays INCONCLUSIVE after the immediate
  checks, and recommend a new SOP be written for the incident type if it recurs.

## Close criteria

- A verdict with evidence, a disposition, and a note on whether the library needs a new SOP for
  this pattern.
