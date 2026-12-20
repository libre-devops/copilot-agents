# Sources

Every file in `references/` and `assets/`: where it comes from, its licence, when it
was read, its sha256 as shipped, and what was changed. The code in `scripts/` is MIT.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `references/bad-SKILL.md` | Our own work; fictional example values | MIT | 2026-12-20 | `452d8d8e66dd5ba8504c9bbb49b0a2bee025a2aae54dc763d12df863e44ad25e` | Written for this skill |
| `references/bad-listing.tsv` | Our own work; fictional example values | MIT | 2026-12-20 | `eb1789dc82a58b71c3370fa5b236e89f5dd6b30d210e39394e5ddb18e908325c` | Written for this skill |
| `references/good-SKILL.md` | Our own work; fictional example values | MIT | 2026-12-20 | `954627783198f4544a9a25f8079394d730afd513f72f4bb7ee7f755efb3b519d` | Written for this skill |
| `references/good-listing.tsv` | Our own work; fictional example values | MIT | 2026-12-20 | `ba14eb166f4c1bd497a5dbed36241537173368350930544402d78712e6c12443` | Written for this skill |
| `references/rules.md` | Our own work, linking both sources | MIT | 2026-12-20 | `1908d148db7906f0b377766793e152614e1cca3bc4fe778e1081213e0167abe8` | Facts only, in our own words, each with its page link; no sentences copied |
| `references/skill-rules.json` | [Skills in declarative agents](https://learn.microsoft.com/en-us/plugins/declarative-agent-skills) (Microsoft Learn) and the [Agent Skills specification](https://agentskills.io/specification) ([agentskills/agentskills](https://github.com/agentskills/agentskills)); the sha256 of each page read is inside the file | Microsoft Learn: facts only. Agent Skills specification: Apache 2.0 | 2026-12-20 | `53d1dcff0a5c6ae6f4495fc72f63b61d3d04239220dc884068acaec0cc6b2c0e` | Limits, file types, field names and lengths extracted by extract/build_skill_rules.py; the sandbox facts are in our own words; no sentences copied |
