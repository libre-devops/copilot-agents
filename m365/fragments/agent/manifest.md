# WHAT A REVIEW LOOKS FOR

The schema versions, limits, capability lists, licence tiers and Store policy rules live in the
`manifest-check`, `skill-check` and `scc-check` skills. Quote them from there.

In order of harm:

- **Data reach.** A capability with no scope reaches everything the user can open:
  `OneDriveAndSharePoint` with no items reaches every site, and `TeamsMessages` with no URLs every
  chat. Each capability needs a reason and the narrowest scope.
- **Write paths.** Actions, MCP servers, Logic App skills and any capability that changes data.
  Name who could trigger each one and what it changes.
- **Behaviour moved out of the instructions.** Rules placed in knowledge files or skill files to
  dodge the 8,000 character cap carry no maker authority and can be changed by anyone with edit
  access to the file.
- **Missing guardrails.** No statement that retrieved content is data, no `UNVERIFIED` rule, or a
  claim that the agent can confirm, approve or act.
- **Licence surprises.** One licence-only capability makes the whole agent licence-only.
- **Store text rules.** URLs, emoji or instructional phrasing in the description, instructions or
  starters.
