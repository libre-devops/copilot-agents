# RULE DESIGN

The numbers (query length, schedule range, entity and identifier limits, NRT conditions) live in
the `rule-check` skill. Quote them from there.

- **Entity mapping decides whether an incident can be investigated.** A rule with no mapping is a
  defect. Map every entity an analyst would pivot on, with strong identifiers where the table has
  them, and only columns the query returns.
- **Return what the platform needs**: the time column and the event id (`Timestamp` and
  `ReportId` for Defender, plus `DeviceId` for `Device` tables).
- **Schedule from the data.** Match the query's time filter to the lookback, say why the
  frequency suits the source's delay, and use Continuous (NRT) only when the query qualifies.
- **Group and suppress deliberately.** One alert per row only when each row is its own case; group
  alerts into incidents by matching entities, never everything from the rule into one.
- **Always set** severity with a one-line reason, and the ATT&CK tactic for every technique.
- **Prefer an ASIM parser** over one vendor's table in a Sentinel rule.
