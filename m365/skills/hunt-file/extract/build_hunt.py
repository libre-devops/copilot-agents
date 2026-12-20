"""Build the hunt-file references from their published sources.

Run from the skill folder: python extract/build_hunt.py

Reads, over the network:
- the hunt schema and hunt template in libre-devops/xdr-detections (MIT);
- the technique to tactic map in the Azure-Sentinel rule template validator (MIT);
- the advanced hunting overview on Microsoft Learn, for how far back a query can read. The page
  carries no licence we can confirm, so the numbers are kept as a fact in our own words, with the
  link; no text is copied.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
ASSETS = HERE.parent / "assets"
AGENT = "libre-devops-hunt-extract/1.0"
TODAY = dt.date.today().isoformat()
XDR = "https://raw.githubusercontent.com/libre-devops/xdr-detections/main/"
KILL_CHAIN = ("https://raw.githubusercontent.com/Azure/Azure-Sentinel/master/.script/tests/"
              "detectionTemplateSchemaValidation/Models/ModelValidationAttributes/KillChainTechniquesHelper.cs")
OVERVIEW = "https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-overview"


def fetch(url: str, accept: str = "*/*") -> str:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": accept})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8-sig")


def need(found, what: str):
    if not found:
        sys.exit(f"build stopped: {what} not found in the source; its shape has changed")
    return found


def write(name: str, data: dict) -> None:
    (REFS / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    REFS.mkdir(exist_ok=True)
    ASSETS.mkdir(exist_ok=True)
    schema = json.loads(fetch(XDR + "schema/hunt.schema.json"))
    schema["$comment"] = (f"Copied from {XDR}schema/hunt.schema.json on {TODAY}. "
                          "https://github.com/libre-devops/xdr-detections, MIT licence.")
    write("hunt.schema.json", schema)
    template = fetch(XDR + "templates/hunt.yaml")
    template = re.sub(r"^# yaml-language-server:[^\n]*\n#?\n?", "", template)
    (ASSETS / "hunt.yaml").write_text(
        f"# Copied from {XDR}templates/hunt.yaml on {TODAY}.\n"
        "# https://github.com/libre-devops/xdr-detections, MIT licence.\n" + template, encoding="utf-8")

    techniques: dict[str, list[str]] = {}
    for tactic, ids in re.findall(r"\{\s*Tactic\.(\w+),\s*new List<string>\(\)\s*\{([^}]*)\}", fetch(KILL_CHAIN)):
        for technique in re.findall(r'"(T\d{4})"', ids):
            techniques.setdefault(technique, []).append(tactic)
    need(len(techniques) > 100, "technique to tactic map")

    page = re.sub(r"\s+", " ", fetch(OVERVIEW, "text/markdown"))
    # The page carries no licence we can confirm: the numbers are kept as a fact in our own words.
    found = need(re.search(r"up to (\d+) days of raw Defender data, or up to (\d+) days of supported data "
                           r"with an eligible Integrated Security Operations Center \(ISOC\) license", page),
                 "the retention statement")
    days, isoc = int(found.group(1)), int(found.group(2))
    write("hunt-facts.json", {
        "read": TODAY,
        "extracted_by": "extract/build_hunt.py",
        "source": OVERVIEW,
        "days": {"default": days, "isoc": isoc,
                 "fact": f"Advanced hunting reads up to {days} days of Defender data, or up to {isoc} days of "
                         "supported data with an eligible ISOC licence."},
        "technique_tactics": {
            "source": KILL_CHAIN.replace("raw.githubusercontent.com/Azure/Azure-Sentinel/master",
                                         "github.com/Azure/Azure-Sentinel/blob/master"),
            "licence": "MIT (Azure/Azure-Sentinel)",
            "map": dict(sorted(techniques.items())),
        },
    })
    print("written: hunt.schema.json, hunt-facts.json, assets/hunt.yaml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
