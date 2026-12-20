"""Build references/regimes.json from the official text of each regime. Never packaged.

Fetches each provision from its official publisher, keeps its text verbatim (whitespace
normalised), and records the source, licence and read date. Each stage of each clock names the
exact phrase of the text that sets its time limit, and the build stops if a phrase is not in the
text it fetched: a stage cannot be written without the words that make it.

    python extract/build_regimes.py            # fetch and write references/regimes.json
    python extract/build_regimes.py --check    # fetch and compare with the committed file

Needs network. Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
OUT = SKILL / "references" / "regimes.json"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) regulation-extract/1.0"

EU_LICENCE = (
    "Official Journal of the European Union, reused under Commission Decision 2011/833/EU on the "
    "reuse of Commission documents (Article 4: all documents shall be available for reuse). "
    "Source acknowledged."
)
UK_LICENCE = "Crown copyright, Open Government Licence v3.0 (legislation.gov.uk)."
US_LICENCE = "A work of the United States Government, in the public domain."
# What a late stage needs, where the text says: each phrase must be in the provision.
GDPR_LATE = {"note": "reasons for the delay are required",
             "phrase": "shall be accompanied by reasons for the delay"}
DORA_LATE = {
    "note": "Article 5(3): the competent authority must be told of the delay, with the reasons, no "
            "later than the time limit",
    "phrase": (
        "shall inform the competent authority thereof without undue delay, but no later than the "
        "respective time limits for the submission of the notification or report, and shall "
        "explain the reasons for the delay"
    ),
}


def cellar(celex: str) -> str:
    return f"https://publications.europa.eu/resource/celex/{celex}"


SOURCES = {
    "gdpr": {
        "url": cellar("32016R0679"),
        "headers": {"Accept": "application/xhtml+xml", "Accept-Language": "eng"},
    },
    "nis2": {
        "url": cellar("32022L2555"),
        "headers": {"Accept": "application/xhtml+xml", "Accept-Language": "eng"},
    },
    "dora-rts": {
        "url": cellar("32025R0301"),
        "headers": {"Accept": "application/xhtml+xml", "Accept-Language": "eng"},
    },
    "uk-gdpr": {"url": "https://www.legislation.gov.uk/eur/2016/679/article/33/data.xml", "headers": {}},
    "hipaa": {
        "url": "https://www.govinfo.gov/link/cfr/45/164?sectionnum=404&year=mostrecent&link-type=xml",
        "headers": {},
    },
    "sec": {
        "url": "https://www.federalregister.gov/documents/full_text/text/2023/08/04/2023-16194.txt",
        "headers": {},
    },
}

# Each regime: where its text is in the source (start and end markers in the normalised text),
# what it is, and its stages. Every stage carries the phrase that sets its limit.
REGIMES = [
    {
        "id": "gdpr-eu",
        "name": "EU GDPR: personal data breach notified to the supervisory authority",
        "instrument": "Regulation (EU) 2016/679 (General Data Protection Regulation)",
        "provision": "Article 33(1)",
        "source": "gdpr",
        "licence": EU_LICENCE,
        "start": "Article 33 Notification of a personal data breach to the supervisory authority 1.",
        "end": " 2. The processor shall notify the controller",
        "stages": [
            {
                "id": "authority",
                "name": "Notify the supervisory authority",
                "limits": [{"after": 72, "unit": "hours", "from": "aware"}],
                "phrase": "not later than 72 hours after having become aware of it",
                "late": GDPR_LATE,
            }
        ],
        "notes": [
            "The text reads 'without undue delay and, where feasible, not later than 72 hours': "
            "the 72 hours is the outer limit, not a target.",
            "A notification made after 72 hours must be accompanied by reasons for the delay.",
        ],
        "note_phrases": [
            "without undue delay and, where feasible, not later than 72 hours",
            "shall be accompanied by reasons for the delay",
        ],
    },
    {
        "id": "uk-gdpr",
        "name": "UK GDPR: personal data breach notified to the regulator",
        "instrument": "UK GDPR (Regulation (EU) 2016/679 as it applies in the United Kingdom)",
        "provision": "Article 33(1)",
        "source": "uk-gdpr",
        "licence": UK_LICENCE,
        "start": "Article 33 1 ",
        "end": " 2 The processor shall notify the controller",
        "stages": [
            {
                "id": "regulator",
                "name": "Notify the regulator named in the provision",
                "limits": [{"after": 72, "unit": "hours", "from": "aware"}],
                "phrase": "not later than 72 hours after having become aware of it",
                "late": GDPR_LATE,
            }
        ],
        "notes": [
            "A notification made after 72 hours must be accompanied by reasons for the delay.",
        ],
        "note_phrases": ["it shall be accompanied by reasons for the delay"],
    },
    {
        "id": "nis2",
        "name": "NIS2: significant incident reported to the CSIRT or competent authority",
        "instrument": "Directive (EU) 2022/2555 (NIS 2 Directive)",
        "provision": "Article 23(4)",
        "source": "nis2",
        "licence": EU_LICENCE,
        "start": "4. Member States shall ensure that, for the purpose of notification under paragraph 1,",
        "end": " 5. The CSIRT or the competent authority shall provide",
        "stages": [
            {
                "id": "early-warning",
                "name": "Early warning",
                "limits": [{"after": 24, "unit": "hours", "from": "aware"}],
                "phrase": "in any event within 24 hours of becoming aware of the significant incident, an early warning",
            },
            {
                "id": "incident-notification",
                "name": "Incident notification",
                "limits": [{"after": 72, "unit": "hours", "from": "aware"}],
                "phrase": "in any event within 72 hours of becoming aware of the significant incident, an incident notification",
            },
            {
                "id": "final-report",
                "name": "Final report",
                "limits": [{"after": 1, "unit": "months", "from": "stage:incident-notification"}],
                "phrase": "a final report not later than one month after the submission of the incident notification",
            },
        ],
        "notes": [
            "A directive: the text is addressed to Member States ('Member States shall ensure'), so "
            "the deadline that binds an entity is in its Member State's law.",
            "A trust service provider has 24 hours, not 72, for the incident notification on "
            "incidents affecting its trust services.",
            "Where the incident is ongoing at the final report, a progress report is due then and a "
            "final report within one month of handling the incident.",
        ],
        "note_phrases": [
            "Member States shall ensure",
            "a trust service provider shall",
            "provide a progress report at that time and a final report within one month of their handling of the incident",
        ],
    },
    {
        "id": "dora",
        "name": "DORA: major ICT-related incident reported by a financial entity",
        "instrument": (
            "Commission Delegated Regulation (EU) 2025/301, supplementing Regulation (EU) 2022/2554 "
            "(Digital Operational Resilience Act)"
        ),
        "provision": "Article 5",
        "source": "dora-rts",
        "licence": EU_LICENCE,
        "start": "Article 5 Time limits for the initial notification, and for the intermediate and final reports",
        "end": " Article 6 Content of the voluntary notification",
        "stages": [
            {
                "id": "initial-notification",
                "name": "Initial notification",
                "limits": [
                    {"after": 4, "unit": "hours", "from": "classified"},
                    {"after": 24, "unit": "hours", "from": "aware"},
                ],
                # Article 5(2): classified as major more than 24 hours after awareness, the four
                # hours from classification replace both limits above.
                "late_start": {
                    "anchor": "classified",
                    "later_than": {"after": 24, "unit": "hours", "from": "aware"},
                    "limits": [{"after": 4, "unit": "hours", "from": "classified"}],
                    "provision": "Article 5(2)",
                    "phrase": (
                        "shall submit the initial notification within four hours from the "
                        "classification of the ICT-related incident as a major incident"
                    ),
                },
                "late": DORA_LATE,
                "phrase": (
                    "within four hours from the classification of the ICT-related incident as a "
                    "major ICT-related incident and no later than 24 hours from the moment the "
                    "financial entity has become aware of the ICT-related incident"
                ),
            },
            {
                "id": "intermediate-report",
                "name": "Intermediate report",
                "limits": [{"after": 72, "unit": "hours", "from": "stage:initial-notification"}],
                "phrase": "at the latest within 72 hours from the submission of the initial notification",
                "late": DORA_LATE,
            },
            {
                "id": "final-report",
                "name": "Final report",
                "limits": [{"after": 1, "unit": "months", "from": "stage:intermediate-report"}],
                "phrase": "no later than one month after either the submission of the intermediate report",
                "late": DORA_LATE,
            },
        ],
        "notes": [
            "Article 5(2): an incident classified as major more than 24 hours after awareness has "
            "four hours from classification for the initial notification.",
            "Article 5(4): a deadline on a weekend day or bank holiday may move to noon of the next "
            "working day, except for the entities in Article 5(5) and any a competent authority "
            "names under Article 5(6). This script does not apply that rule.",
            "The final report runs from the latest updated intermediate report, where there is one.",
        ],
        "note_phrases": [
            "classifies that ICT-related incident as major at a later stage",
            "by noon of the next working day",
            "after the latest updated intermediate report",
        ],
    },
    {
        "id": "hipaa",
        "name": "HIPAA: breach of unsecured protected health information notified to individuals",
        "instrument": "45 CFR Part 164, Subpart D",
        "provision": "45 CFR 164.404(a)(2) and (b)",
        "source": "hipaa",
        "licence": US_LICENCE,
        "start": "(2) Breaches treated as discovered.",
        "end": " (c) Implementation specifications",
        "stages": [
            {
                "id": "individuals",
                "name": "Notify affected individuals",
                "limits": [{"after": 60, "unit": "days", "from": "aware"}],
                "phrase": "in no case later than 60 calendar days after discovery of a breach",
            }
        ],
        "notes": [
            "Discovery is the first day the breach is known, or by exercising reasonable diligence "
            "would have been known: give that time as --aware.",
            "The limit applies 'except as provided in 164.412'. Other notices in Subpart D are not "
            "counted here.",
        ],
        "note_phrases": [
            "as of the first day on which such breach is known to the covered entity",
            "Except as provided in § 164.412",
        ],
    },
    {
        "id": "sec-8k-1.05",
        "name": "SEC Form 8-K Item 1.05: material cybersecurity incident disclosed by a registrant",
        "instrument": (
            "Form 8-K, General Instruction B.1, as amended by SEC Release 33-11216 "
            "(88 FR 51896, 4 August 2023)"
        ),
        "provision": "General Instruction B.1",
        "source": "sec",
        "source_phrases": [
            "[Release Nos. 33-11216; 34-97989; File No. S7-09-22]",
            "Federal Register Volume 88, Number 149",
            "[Pages 51896-51945]",
        ],
        "licence": US_LICENCE,
        "start": "B. Events To Be Reported and Time for Filing of Reports 1.",
        "end": " * * * * *",
        "stages": [
            {
                "id": "form-8k",
                "name": "File Form 8-K under Item 1.05",
                "limits": [{"after": 4, "unit": "business_days", "from": "determined"}],
                "phrase": (
                    "A report pursuant to Item 1.05 is to be filed within four business days after "
                    "the registrant determines that it has experienced a material cybersecurity incident"
                ),
            }
        ],
        "notes": [
            "The clock runs from the materiality determination, not from detection: give it as "
            "--determined.",
            "If the event falls on a Saturday, Sunday or holiday on which the Commission is not open "
            "for business, the period begins on, and includes, the first business day after. Pass "
            "those holidays with --holiday: the script knows only weekends.",
            "Item 1.05(c) and (d) allow delays in stated circumstances; this script does not apply "
            "them.",
        ],
        "note_phrases": [
            "the four business day period shall begin to run on, and include, the first business day thereafter",
        ],
    },
]


def fetch(source: dict) -> tuple[str, str]:
    request = urllib.request.Request(source["url"], headers={"User-Agent": USER_AGENT, **source["headers"]})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed URLs)
        body = response.read().decode("utf-8", errors="replace")
        return body, response.geturl()


def plain(markup: str) -> str:
    text = re.sub(r"<[^>]+>", " ", markup)
    text = html.unescape(text)
    text = re.sub(r"\[\[Page \d+\]\]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def cut(text: str, start: str, end: str, where: str) -> str:
    i = text.find(start)
    if i < 0:
        raise SystemExit(f"{where}: start marker not found: {start!r}")
    j = text.find(end, i + len(start))
    if j < 0:
        raise SystemExit(f"{where}: end marker not found: {end!r}")
    return text[i:j].strip()


def build() -> dict:
    texts: dict[str, tuple[str, str]] = {}
    for key, source in SOURCES.items():
        body, final_url = fetch(source)
        texts[key] = (plain(body), final_url)
        print(f"read {key}: {len(texts[key][0])} characters from {final_url}", file=sys.stderr)
    today = dt.date.today().isoformat()
    regimes = []
    for regime in REGIMES:
        text, final_url = texts[regime["source"]]
        provision = cut(text, regime["start"], regime["end"], regime["id"])
        for phrase in regime.get("source_phrases", []):
            if phrase not in text and phrase not in texts[regime["source"]][0]:
                raise SystemExit(f"{regime['id']}: source phrase not found: {phrase!r}")
        for stage in regime["stages"]:
            phrases = [stage["phrase"]]
            phrases += [stage[k]["phrase"] for k in ("late", "late_start") if k in stage]
            for phrase in phrases:
                if phrase not in provision:
                    raise SystemExit(f"{regime['id']} {stage['id']}: phrase not in the text: {phrase!r}")
        for phrase in regime["note_phrases"]:
            if phrase not in provision:
                raise SystemExit(f"{regime['id']}: note phrase not in the text: {phrase!r}")
        entry = {k: v for k, v in regime.items() if k not in ("source", "start", "end", "source_phrases")}
        entry["source_url"] = SOURCES[regime["source"]]["url"]
        entry["resolved_url"] = final_url
        entry["read"] = today
        entry["text"] = provision
        regimes.append(entry)
    return {
        "about": (
            "Notification clocks for incident and breach reporting, each with the verbatim text of "
            "the provision that sets it. Built by extract/build_regimes.py; do not edit by hand."
        ),
        "read": today,
        "regimes": regimes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the committed file")
    args = parser.parse_args()
    data = build()
    rendered = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        committed = json.loads(OUT.read_text(encoding="utf-8"))
        changed = [
            new["id"] for new, old in zip(data["regimes"], committed["regimes"])
            if new["text"] != old["text"]
        ]
        if changed or len(data["regimes"]) != len(committed["regimes"]):
            print(f"source text changed for: {', '.join(changed) or 'the regime list'}")
            return 1
        print("every regime's text matches the committed file")
        return 0
    OUT.write_text(rendered, encoding="utf-8")
    print(f"wrote {OUT.relative_to(SKILL)}: {len(data['regimes'])} regimes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
