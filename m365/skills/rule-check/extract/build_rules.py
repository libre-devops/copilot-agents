"""Build the rule-check references from their published sources.

Run from the skill folder: python extract/build_rules.py

Reads, over the network:
- the Defender XDR custom detection rule schema, the rule metadata schema and the rule template
  (Libre DevOps, MIT);
- the Microsoft Sentinel analytics rule template validator in Azure/Azure-Sentinel (MIT), the code
  that checks every rule template contributed to that repository;
- the Microsoft.SecurityInsights REST API specification in Azure/azure-rest-api-specs (MIT), for
  ARM alert rule resources;
- the Defender XDR custom detection rules page and the Sentinel analytics rule pages on Microsoft
  Learn (read as Markdown), for limits stated only in prose. Those pages carry no licence we can
  confirm, so each limit is kept as a fact in our own words, with its link; no text is copied.

Every value is parsed from its source, and each prose limit is written only when a short pattern
for it is found on the page. Any change in a source's shape stops the build.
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
AGENT = "libre-devops-rule-extract/1.0"
TODAY = dt.date.today().isoformat()

XDR_SCHEMA = ("https://raw.githubusercontent.com/libre-devops/"
              "terraform-msgraph-xdr-custom-detection-rules/main/schema/custom-detection.schema.json")
XDR_META = "https://raw.githubusercontent.com/libre-devops/xdr-detections/main/schema/rule-metadata.schema.json"
SENTINEL = ("https://raw.githubusercontent.com/Azure/Azure-Sentinel/master/.script/tests/"
            "detectionTemplateSchemaValidation/Models/")
SENTINEL_HOME = ("https://github.com/Azure/Azure-Sentinel/tree/master/.script/tests/"
                 "detectionTemplateSchemaValidation")
SPEC_DIR = ("https://raw.githubusercontent.com/Azure/azure-rest-api-specs/main/specification/"
            "securityinsights/resource-manager/Microsoft.SecurityInsights/SecurityInsights/")
SPEC_VERSION = "preview/2025-10-01-preview"
LEARN_CDR = "https://learn.microsoft.com/en-us/defender-xdr/custom-detection-rules"
LEARN_SENTINEL = "https://learn.microsoft.com/en-us/azure/sentinel/"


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


# ---------------------------------------------------------------- xdr-detections schemas


XDR_TEMPLATE = "https://raw.githubusercontent.com/libre-devops/xdr-detections/main/templates/rule.yaml"


def copy_template() -> None:
    """The xdr-detections rule template, as the starting point for a new Defender rule."""
    text = fetch(XDR_TEMPLATE)
    header = (f"# Copied from {XDR_TEMPLATE} on {TODAY}.\n"
              "# https://github.com/libre-devops/xdr-detections, MIT licence.\n")
    (HERE.parent / "assets" / "xdr-rule.yaml").write_text(header + text, encoding="utf-8")


def copy_xdr() -> None:
    for url, name, home in (
        (XDR_SCHEMA, "xdr-custom-detection.schema.json",
         "https://github.com/libre-devops/terraform-msgraph-xdr-custom-detection-rules"),
        (XDR_META, "xdr-rule-metadata.schema.json", "https://github.com/libre-devops/xdr-detections"),
    ):
        schema = json.loads(fetch(url))
        schema["$comment"] = f"Copied from {url} on {TODAY}. {home}, MIT licence."
        write(name, schema)


# ---------------------------------------------------------------- Sentinel template validator


def csharp_enum(source: str, name: str) -> list[str]:
    body = need(re.search(r"enum\s+" + name + r"\s*\{(.*?)\}", source, re.S), f"enum {name}")
    body = re.sub(r"//[^\n]*", "", body.group(1))
    return [re.split(r"\s*=", item.strip())[0] for item in body.split(",") if item.strip()]


def csharp_properties(source: str) -> dict:
    """Each JsonProperty with Required and the validation attributes that sit with it."""
    out = {}
    for block in re.split(r"\{\s*get;", source):
        start = block.rfind("[JsonProperty(")
        if start < 0:
            continue
        block = block[start:]
        name = re.match(r'\[JsonProperty\("(\w+)"', block)
        prop: dict = {"required": "Required.Always" in block.split("]", 1)[0]}
        if m := re.search(r"public\s+(?:(?:override|virtual|abstract)\s+)*([\w<>.,]+(?:\s*<[^>]*>)?)\s+\w+\s*$", block):
            prop["type"] = m.group(1).split(".")[-1]
        if m := re.search(r"StringLength\((\d+)(?:,\s*MinimumLength\s*=\s*(\d+))?\)", block):
            prop["max_length"] = int(m.group(1))
            if m.group(2):
                prop["min_length"] = int(m.group(2))
        if m := re.search(r"\[Range\((\d+),\s*(\d+)\)\]", block):
            prop["range"] = [int(m.group(1)), int(m.group(2))]
        if m := re.search(r'RangeTimeSpanIsoFormat\("([^"]+)",\s*"([^"]+)"\)', block):
            prop["timespan_range"] = [m.group(1), m.group(2)]
        if m := re.search(r"DictionaryLength\((\d+)\)", block):
            prop["max_entries"] = int(m.group(1))
        if m := re.search(r"maxKeyLength:\s*(\d+),\s*maxValueLength:\s*(\d+)", block):
            prop["max_key_length"], prop["max_value_length"] = int(m.group(1)), int(m.group(2))
        if m := re.search(r'DictionaryKeyMatchesRegex\("([^"]+)"\)', block):
            prop["key_pattern"] = m.group(1).replace("\\\\", "\\")
        if m := re.search(r'DictionaryValueMatchesRegex\("([^"]+)"\)', block):
            prop["value_pattern"] = m.group(1).replace("\\\\", "\\")
        if m := re.search(r"ValidEntityMappings\(entityMappingsMinLength:\s*(\d+),\s*entityMappingsMaxLength:"
                          r"\s*(\d+),\s*fieldMappingsMinLength:\s*(\d+),\s*fieldMappingsMaxLength:\s*(\d+)\)",
                          block):
            prop["entity_mappings"] = [int(x) for x in m.groups()]
        if m := re.search(r"MaxAmountOfDynamicContentPlaceHolders\((\d+)\)", block):
            prop["max_placeholders"] = int(m.group(1))
        if "NonEmptyString" in block:
            prop["non_empty"] = True
        out[name.group(1)] = prop
    return out


def sentinel_templates() -> None:
    files = {name: fetch(SENTINEL + name + ".cs") for name in (
        "AnalyticsTemplateInternalModelBase", "QueryBasedTemplateInternalModel",
        "ScheduledTemplateInternalModel", "NrtTemplateInternalModel", "EntityMapping", "FieldMapping",
        "EventGroupingSettings", "AlertDetailsOverride", "AttackTactic", "EntityType", "AlertRuleKind",
        "EntityMappingIdentifiers", "ScheduledTemplateTimeSpanConverter",
        "ScheduledTemplateTriggerOperatorConverter")}
    attrs = {name: fetch(SENTINEL + "ModelValidationAttributes/" + name + ".cs") for name in (
        "PeriodGreaterThanOrEqualFrequencyAttribute", "FrequencyLimitationForLongPeriodQuery",
        "QueryBasedTemplateVersionValidator", "NewEntityMappingsAttribute",
        "KillChainTechniquesHelper", "ValidEntityMappingsAttribute")}

    base = csharp_properties(files["AnalyticsTemplateInternalModelBase"])
    query = csharp_properties(files["QueryBasedTemplateInternalModel"])
    scheduled = csharp_properties(files["ScheduledTemplateInternalModel"])
    nrt = csharp_properties(files["NrtTemplateInternalModel"])
    need("query" in query and "queryFrequency" in scheduled and "kind" in nrt, "template properties")
    kinds = {"Scheduled": {**base, **query, **scheduled}, "NRT": {**base, **query, **nrt}}
    nested = {name: csharp_properties(files[name])
              for name in ("EntityMapping", "FieldMapping", "EventGroupingSettings", "AlertDetailsOverride")}

    identifiers = {}
    for block in re.split(r"\{\s*EntityType\.", files["EntityMappingIdentifiers"])[1:]:
        name = re.match(r"(\w+)", block).group(1)
        ids = need(re.search(r"Identifiers = new List<string>\(\)\s*\{([^}]*)\}", block), f"{name} identifiers")
        required = re.search(r"RequiredIdentifiers = new List<List<string>>\(\)\s*\{(.*?)\}\s*\}", block, re.S)
        combos = re.findall(r"new List<string>\(\)\s*\{([^}]*)\}", required.group(1) + "}") if required else []
        identifiers[name] = {
            "identifiers": re.findall(r'"(\w+)"', ids.group(1)),
            "required_one_of": [re.findall(r'"(\w+)"', combo) for combo in combos],
        }
    need(len(identifiers) > 10 and identifiers.get("Account", {}).get("required_one_of"), "entity identifiers")

    techniques: dict[str, list[str]] = {}
    for tactic, ids in re.findall(r"\{\s*Tactic\.(\w+),\s*new List<string>\(\)\s*\{([^}]*)\}",
                                  attrs["KillChainTechniquesHelper"]):
        for technique in re.findall(r'"(T\d{4})"', ids):
            techniques.setdefault(technique, []).append(tactic)
    need(len(techniques) > 100, "technique to tactic map")

    def message(source: str) -> str:
        return need(re.search(r'base\("([^"]+)"\)', source), "validator message").group(1)

    old_columns = re.findall(r'ColumnName\s*=\s*"(\w+CustomEntity)"', attrs["NewEntityMappingsAttribute"])
    version = need(re.search(r'new Regex\(@"([^"]+)"\)', attrs["QueryBasedTemplateVersionValidator"]),
                   "version pattern").group(1)
    column = need(re.search(r'_laColumnNameRegex = new Regex\("([^"]+)"\)',
                            attrs["ValidEntityMappingsAttribute"]), "column pattern").group(1)
    column_max = need(re.search(r"_laColumnNameMaxLength = (\d+)", attrs["ValidEntityMappingsAttribute"]),
                      "column length").group(1)
    operators = re.findall(r'case "(\w+)":', files["ScheduledTemplateTriggerOperatorConverter"])
    units = re.findall(r"case '(\w)':", files["ScheduledTemplateTimeSpanConverter"])
    need(operators and units and len(old_columns) >= 6, "converters and old entity columns")

    write("sentinel-template-rules.json", {
        "source": SENTINEL_HOME,
        "licence": "MIT (Azure/Azure-Sentinel)",
        "read": TODAY,
        "extracted_by": "extract/build_rules.py",
        "note": "Parsed from the analytics rule template validator that checks templates contributed "
                "to the Azure-Sentinel repository. Property names, limits and enums are as that code has them.",
        "kinds": kinds,
        "nested": nested,
        "enums": {
            "kind": csharp_enum(files["AlertRuleKind"], "AlertRuleKind"),
            "severity": csharp_enum(files["QueryBasedTemplateInternalModel"], "Severity"),
            "triggerOperator": operators,
            "tactics": csharp_enum(files["AttackTactic"], "AttackTactic"),
            "entityType": csharp_enum(files["EntityType"], "EntityType"),
            "aggregationKind": csharp_enum(files["EventGroupingSettings"], "EventGroupingAggregationKind"),
        },
        "timespan_units": units,
        "entity_identifiers": identifiers,
        "column_pattern": column.replace("\\\\", "\\"),
        "column_max_length": int(column_max),
        "version_pattern": version,
        "old_entity_columns": old_columns,
        "technique_tactics": dict(sorted(techniques.items())),
        "messages": {
            "period_at_least_frequency": message(attrs["PeriodGreaterThanOrEqualFrequencyAttribute"]),
            "long_period_frequency": message(attrs["FrequencyLimitationForLongPeriodQuery"]),
            "version": message(attrs["QueryBasedTemplateVersionValidator"]),
        },
    })


# ---------------------------------------------------------------- ARM alert rules


def resolve(spec: dict, node: dict, depth: int = 0) -> dict:
    if "$ref" in node and node["$ref"].startswith("#/definitions/"):
        node = spec["definitions"][node["$ref"].split("/")[-1]]
    out: dict = {}
    for key in ("type", "format", "enum"):
        if key in node:
            out[key] = node[key]
    if node.get("readOnly"):
        out["read_only"] = True
    props: dict = {}
    required: list = list(node.get("required", []))
    for parent in node.get("allOf", []):
        if parent.get("$ref", "").startswith("#/definitions/"):
            inherited = resolve(spec, parent, depth + 1)
            props.update(inherited.get("properties", {}))
            required += inherited.get("required", [])
    if depth < 6:
        for name, sub in node.get("properties", {}).items():
            props[name] = resolve(spec, sub, depth + 1)
        if "items" in node:
            out["items"] = resolve(spec, node["items"], depth + 1)
    if props:
        out["properties"] = props
        out["type"] = "object"
    if required:
        out["required"] = sorted(set(required))
    return out


def sentinel_arm() -> None:
    url = SPEC_DIR + SPEC_VERSION + "/openapi.json"
    spec = json.loads(fetch(url))
    defs = spec["definitions"]
    kinds = need(defs.get("AlertRuleKind", {}).get("enum"), "AlertRuleKind")
    need("NRT" in kinds and "NrtAlertRuleProperties" in defs, "NRT alert rules")
    write("sentinel-arm-rules.json", {
        "source": url.replace("raw.githubusercontent.com/Azure/azure-rest-api-specs/main",
                              "github.com/Azure/azure-rest-api-specs/blob/main"),
        "licence": "MIT (Azure/azure-rest-api-specs)",
        "api_version": SPEC_VERSION.split("/")[-1],
        "read": TODAY,
        "extracted_by": "extract/build_rules.py",
        "resource_type": "Microsoft.SecurityInsights/alertRules",
        "kinds": kinds,
        "properties": {
            "Scheduled": resolve(spec, defs["ScheduledAlertRuleProperties"]),
            "NRT": resolve(spec, defs["NrtAlertRuleProperties"]),
        },
    })


# ---------------------------------------------------------------- prose limits


def stated(page: str, pattern: str, fact: str, source: str) -> dict:
    """`fact`, in our own words, once `pattern` confirms the page still states it."""
    flat = re.sub(r"\s+", " ", page)
    need(re.search(pattern, flat), f"{pattern!r} on {source}")
    return {"fact": fact, "source": source}


def defender_custom_detections() -> None:
    page = fetch(LEARN_CDR, "text/markdown")
    updated = re.search(r"^updated_at:\s*(\S+)", page, re.M)
    nrt_row = need(re.search(r"\|\s*-\s*`AlertEvidence`.*", page), "NRT table row").group(0)
    defender_cell, sentinel_cell = [re.sub(r"\([^)]*\)", "", c) for c in nrt_row.split("|") if c.strip()][:2]
    lookbacks = {}
    for every, label, ours, lookback in (("PT24H", "every 24 hours", "every 24 hours", "30 days"),
                                         ("PT12H", "every 12 hours", "every 12 hours", "48 hours"),
                                         ("PT3H", "every three hours", "every three hours", "12 hours"),
                                         ("PT1H", "hourly", "every hour", "four hours")):
        pattern = rf"\*\*{label}\*\*, the lookback period is \*\*{lookback}\*\*"
        fact = f"A rule that runs {ours} looks back {lookback}."
        lookbacks[every] = {"lookback": lookback, **stated(page, pattern, fact, LEARN_CDR)}
    lookbacks["P1D"] = lookbacks["PT24H"]
    columns = need(re.search(r"#### Required columns in the query results(.*?)####", page, re.S),
                   "required columns").group(1)
    write("defender-custom-detection.json", {
        "source": LEARN_CDR,
        "page_updated": updated.group(1)[:10] if updated else None,
        "read": TODAY,
        "extracted_by": "extract/build_rules.py",
        "note": "Facts from the page, in our own words, each with its link. No text from the page is copied.",
        "lookback_by_frequency": lookbacks,
        "nrt": {
            "frequency": "PT0S",
            "defender_tables": re.findall(r"`(\w+)`", defender_cell),
            "sentinel_tables": re.findall(r"`(\w+)`", sentinel_cell),
            "email_events_excluded_columns": ["LatestDeliveryLocation", "LatestDeliveryAction"],
            "rules": {
                "one_table": stated(page, r"one table only", "A Continuous (NRT) rule reads one table only.",
                                    LEARN_CDR),
                "no_join_union_externaldata": stated(
                    page, r"joins, unions, or the `externaldata`",
                    "A Continuous (NRT) rule cannot use join, union or externaldata.", LEARN_CDR),
                "no_comments": stated(page, r"comments line", "A Continuous (NRT) rule cannot hold comments.",
                                      LEARN_CDR),
                "email_events_columns": stated(
                    page, r"`EmailEvents` \(except `LatestDeliveryLocation` and `LatestDeliveryAction`",
                    "EmailEvents can run continuously, but not with its LatestDeliveryLocation or "
                    "LatestDeliveryAction columns.", LEARN_CDR),
            },
        },
        "recommended_columns": {
            "time": ["Timestamp", "TimeGenerated"],
            "endpoint": ["DeviceId", "ReportId"],
            "other": ["Timestamp", "ReportId"],
            "impacted_asset": re.findall(r"^\s+- `(\w+)`", columns, re.M),
            **stated(page, r"Defender for Endpoint tables\*\*, include `DeviceId` and `ReportId`.*?"
                           r"all other Defender tables\*\*, project `Timestamp` and `ReportId`",
                     "Return DeviceId and ReportId from Defender for Endpoint tables, and Timestamp and "
                     "ReportId from other Defender tables, so each alert links to the event behind it.",
                     LEARN_CDR),
        },
        "time_filter": stated(page, r"time filters in your query with the lookback period",
                              "Results outside the lookback are not used: match the query's time filter to the "
                              "lookback.", LEARN_CDR),
        "entity_columns": stated(page, r"columns that aren't returned by your query",
                                 "An entity mapping can use only a column the query returns.", LEARN_CDR),
    })


def sentinel_limits() -> None:
    scheduled = fetch(LEARN_SENTINEL + "scheduled-rules-overview", "text/markdown")
    create = fetch(LEARN_SENTINEL + "create-analytics-rules", "text/markdown")
    nrt = fetch(LEARN_SENTINEL + "near-real-time-rules", "text/markdown")
    write("sentinel-limits.json", {
        "source": LEARN_SENTINEL,
        "read": TODAY,
        "extracted_by": "extract/build_rules.py",
        "note": "Limits from the Sentinel analytics rule pages, in our own words, each with its link. No text "
                "from the pages is copied.",
        "query": stated(scheduled, r"between 1 and 10,000 characters and can't contain \"`search \*`\" or "
                        r"\"`union \*`\"", "A scheduled rule's query is 1 to 10,000 characters and cannot use "
                        "search * or union *.", LEARN_SENTINEL + "scheduled-rules-overview"),
        "schedule_range": stated(scheduled, r"from \*\*5 minutes\*\* to \*\*14 days\*\*",
                                 "The query interval and the lookback each run from 5 minutes to 14 days.",
                                 LEARN_SENTINEL + "scheduled-rules-overview"),
        "lookback_at_least_interval": stated(create, r"longer than or equal to the query interval",
                                             "The lookback must be at least as long as the query interval.",
                                             LEARN_SENTINEL + "create-analytics-rules"),
        "nrt_rules_per_customer": stated(nrt, r"No more than 50 rules can be defined per customer",
                                         "At most 50 NRT rules per customer.",
                                         LEARN_SENTINEL + "near-real-time-rules"),
        "nrt_alerts": stated(nrt, r"up to 30 single-event alerts",
                             "An NRT rule produces at most 30 single-event alerts.",
                             LEARN_SENTINEL + "near-real-time-rules"),
    })


def main() -> int:
    REFS.mkdir(exist_ok=True)
    copy_xdr()
    copy_template()
    sentinel_templates()
    sentinel_arm()
    defender_custom_detections()
    sentinel_limits()
    print("written: " + ", ".join(sorted(p.name for p in REFS.glob("*.json"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
