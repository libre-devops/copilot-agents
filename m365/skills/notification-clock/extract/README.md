# Building the regime data

`build_regimes.py` writes `references/regimes.json`. It is never packaged with the skill.

| Regime | Provision | Publisher and URL | Licence |
|---|---|---|---|
| `gdpr-eu` | Regulation (EU) 2016/679, Article 33(1) | Publications Office of the EU, `https://publications.europa.eu/resource/celex/32016R0679` | Commission Decision 2011/833/EU on reuse (Article 4), source acknowledged |
| `uk-gdpr` | UK GDPR, Article 33(1) | legislation.gov.uk, `https://www.legislation.gov.uk/eur/2016/679/article/33/data.xml` | Open Government Licence v3.0 |
| `nis2` | Directive (EU) 2022/2555, Article 23(4) | Publications Office of the EU, CELEX 32022L2555 | Commission Decision 2011/833/EU |
| `dora` | Commission Delegated Regulation (EU) 2025/301, Article 5 | Publications Office of the EU, CELEX 32025R0301 | Commission Decision 2011/833/EU |
| `hipaa` | 45 CFR 164.404(a)(2) and (b) | GovInfo, most recent annual CFR edition (2025, revised as of 1 October 2025) | United States Government work, public domain |
| `sec-8k-1.05` | Form 8-K General Instruction B.1, as amended | Federal Register, 88 FR 51896 (4 August 2023), Release No. 33-11216 | United States Government work, public domain |

Read on 20 December 2026. The EU texts are the versions the Official Journal published; a later
amendment is not shown until the extract is changed to read a consolidated version.

## How it works

1. Fetch each source with a generic user agent (no sign-in, no personal details).
2. Strip the markup, normalise white space, and cut the provision between fixed start and end
   markers.
3. Stop if any stage's phrase, late-report or late-classification phrase, any note's phrase, or a
   source identifier is missing from the text.
   Every time limit in the data is tied to the words that set it.
4. Write the provision verbatim, with its source URL, the URL it resolved to, the licence and the
   read date.

## Run it

```sh
python extract/build_regimes.py            # rebuild references/regimes.json
python extract/build_regimes.py --check    # exit 1 when a source's text has changed
```

Read the diff before committing a rebuild. A changed text is a reason to ask the legal team, not
to accept the new numbers quietly.

## Left out, and why

- **Notices beyond the first clock** in a regime (for example the other notices in 45 CFR Part 164
  Subpart D): only the provisions listed above were read.
- **The SEC Form 8-K PDF** on sec.gov refuses a generic user agent, so the amended instruction is
  read from the Federal Register final rule instead.
- **Regimes not listed** were not read. Add one by adding its source and stages here, never by
  typing its text.
