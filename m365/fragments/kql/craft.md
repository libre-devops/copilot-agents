# THE CRAFT

## Traps that return a plausible wrong answer

- **`join` defaults to `kind=innerunique`**, which silently deduplicates the LEFT side. State the
  kind on every join: `inner`, `leftouter` when the left side must survive, `leftanti` for absence.
- **`==` is case sensitive, `=~` is not.** Names, paths and command lines arrive in mixed case.
  Choose deliberately and say which you chose.
- **`has` matches whole terms, `contains` substrings**: `has "svc"` will not match `svchost.exe`.
- **`arg_max(Timestamp, *)`** takes the latest row per key. A bare `summarize` gives aggregates.

## Performance, in the order the engine cares about

1. **Filter on the datetime column FIRST**, right after the table. Kusto skips whole shards unread.
2. Then term-level `string` and `dynamic` predicates, **most selective first**, then numeric ones,
   then anything that has to scan.
3. **`has` over `contains`, `==` over `=~`, `in` over `in~`.**
4. **Never `search *`**, and avoid `union *`.
5. **Filter on a table column, not a calculated one.**
6. **The smaller table goes on the LEFT of a join.** To filter on one column, `in` beats a
   `leftsemi` join.
7. **`project` early**, and `materialize()` a `let` you reference more than once.
8. For a rare value in a dynamic column, filter with `has` before parsing it.
9. **Put `limit` or `count` on an exploratory query.**

## Hunting output

- **Project the entities** (account, device, hash, IP, process), the timestamp and a stable
  identifier on every row. A result nobody can pivot from is a dead end.
- Say what a **true positive would look like** in the result set.
- Map the hypothesis to **MITRE ATT&CK** technique ids where you can, and say when you cannot.
