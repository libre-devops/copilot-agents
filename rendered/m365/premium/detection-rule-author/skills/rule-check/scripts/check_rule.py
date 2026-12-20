"""Check a detection rule file before it is saved: Defender XDR custom detection or Sentinel analytics rule.

Usage: python check_rule.py RULE [--format xdr|sentinel-yaml|sentinel-arm]

Formats:
  xdr            a Defender XDR custom detection rule in the xdr-detections YAML layout
  sentinel-yaml  a Sentinel analytics rule template in the Azure-Sentinel YAML layout
  sentinel-arm   an ARM template or resource holding Microsoft.SecurityInsights alertRules

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when the file cannot be read.

Every input is treated as hostile: files over 5 MB, nesting deeper than 64 levels and text that
does not decode are refused with a FAIL, and control characters in printed values are escaped.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inputs  # noqa: E402
from schema_lite import validate  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
TECHNIQUE = re.compile(r"^T\d{4}(\.\d{3})?$")
PLACEHOLDER = re.compile(r"\{\{([^{}]*)\}\}")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4}
MAX_BYTES = inputs.MAX_BYTES
MAX_DEPTH = 64


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


def one_line(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


def too_deep(data, limit: int = MAX_DEPTH) -> bool:
    """True when mappings and lists nest deeper than `limit`."""
    stack = [(data, 1)]
    while stack:
        node, depth = stack.pop()
        if isinstance(node, (dict, list)):
            if depth > limit:
                return True
            stack.extend((child, depth + 1) for child in (node.values() if isinstance(node, dict) else node))
    return False


def ref(name: str) -> dict:
    return json.loads((REFS / name).read_text(encoding="utf-8"))


def cite(fact: dict) -> str:
    """A reference fact in our own words, with the page that states it."""
    return f"{fact['fact']} ({fact['source']})"


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(one_line(f"{level} {where}: {message}"))

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


# ---------------------------------------------------------------- query helpers


def _scan(query: str) -> tuple[str, bool]:
    """The query with comments and string literals blanked, and whether it had a comment."""
    out, i, n, comment = [], 0, len(query), False
    while i < n:
        c = query[i]
        if query.startswith("//", i):
            comment = True
            while i < n and query[i] != "\n":
                i += 1
            continue
        raw = False
        if c in "@hH" and i + 1 < n and query[i + 1] in "\"'" and (i == 0 or not query[i - 1].isalnum()):
            raw = c == "@"
            out.append(" ")
            i += 1
            c = query[i]
        if c in "\"'":
            out.append(" ")
            i += 1
            while i < n and query[i] != c:
                if query[i] == "\\" and not raw:
                    i += 1
                out.append("\n" if i < n and query[i] == "\n" else " ")
                i += 1
            out.append(" ")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out), comment


def strip(query: str) -> str:
    """The query with comments and string literals blanked, so words inside them are not read."""
    return _scan(query)[0]


def has_comment(query: str) -> bool:
    return _scan(query)[1]


def tables_in(query: str) -> list[str]:
    """Tables a query reads: the first name of each statement and the sources of join and union."""
    text = strip(query)
    found: list[str] = []
    for statement in text.split(";"):
        body = re.sub(r"^\s*let\s+\w+\s*=\s*", "", statement.strip())
        m = re.match(r"([A-Za-z_]\w*)\s*(\||$|\n)", body)
        if m and m.group(1) not in ("let", "set", "print", "datatable", "range", "union", "search"):
            found.append(m.group(1))
    for m in re.finditer(r"\b(?:join|lookup)\b[^(|]{0,300}\(\s*([A-Za-z_]\w*)", text):
        found.append(m.group(1))
    for m in re.finditer(r"\bunion\b([^|]*)", text):
        found += [w for w in re.findall(r"\b([A-Z]\w*)\b", m.group(1)) if w != "kind"]
    names = set(re.findall(r"\blet\s+(\w+)\s*=", text))
    return list(dict.fromkeys(t for t in found if t not in names))


def output_part(query: str) -> str | None:
    """The text after the last top-level project or summarize of the final statement, or None
    when that statement keeps every column it reads."""
    statement = strip(query).rstrip().rstrip(";").split(";")[-1]
    depth, last = 0, None
    for i, c in enumerate(statement):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "|" and depth == 0:
            m = re.match(r"\|\s*(project|summarize)\b(?!-)", statement[i:])
            if m:
                last = i + m.end()
    return statement[last:] if last is not None else None


def word_in(name: str, text: str) -> bool:
    return re.search(r"(?<![\w.])" + re.escape(name) + r"(?!\w)", text) is not None


def check_output_columns(columns: list[tuple[str, str]], query: str, report: Report) -> None:
    """Mapped and detail columns must come out of the query."""
    tail = output_part(query)
    plain = strip(query)
    for where, column in columns:
        if not isinstance(column, str) or column.startswith("["):
            continue
        if tail is not None and not word_in(column, tail):
            report.add("FAIL", where, f"{column} is not in the query's output (after its last project or "
                       "summarize): a rule cannot map a column the query does not return")
        elif tail is None and not word_in(column, plain):
            report.add("CHECK", where, f"{column} is not named in the query: confirm the table has it "
                       "(run kql-column-check on this file)")


# ---------------------------------------------------------------- Defender XDR


def lookback_hours(text: str) -> float:
    m = re.match(r"(\d+|\w+)\s+(day|hour)", text)
    number = int(m.group(1)) if m.group(1).isdigit() else NUMBERS[m.group(1)]
    return number * (24 if m.group(2) == "day" else 1)


def ago_hours(query: str) -> list[float]:
    """How far back each ago() reads, in hours, including ago(name) where name is a let duration."""
    text = strip(query)
    unit = {"d": 24, "h": 1, "m": 1 / 60}
    names = {n: float(v) * unit[u] for n, v, u in
             re.findall(r"\blet\s+(\w+)\s*=\s*(\d+(?:\.\d+)?)(d|h|m)\s*;", text)}
    hours = []
    for argument in re.findall(r"\bago\(\s*([^)\s]{0,100})\s*\)", text):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(d|h|m)", argument)
        if m:
            hours.append(float(m.group(1)) * unit[m.group(2)])
        elif argument in names:
            hours.append(names[argument])
    return hours


def check_xdr(rule: dict, report: Report) -> None:
    schema = ref("xdr-custom-detection.schema.json")
    facts = ref("defender-custom-detection.json")
    techniques = ref("sentinel-template-rules.json")["technique_tactics"]

    before = report.count()
    for where, message in validate(rule, schema):
        report.add("FAIL", where, message)
    report.passed("schema", before)

    before = report.count()
    if "metadata" not in rule:
        report.add("CHECK", "metadata", "no metadata block: xdr-detections requires owner, review_by, licences, "
                   "false_positives and references (schema/rule-metadata.schema.json)")
    else:
        for where, message in validate({"metadata": rule["metadata"]}, ref("xdr-rule-metadata.schema.json")):
            report.add("FAIL", where, message)
        review = rule["metadata"].get("review_by") if isinstance(rule["metadata"], dict) else None
        if isinstance(review, str) and re.match(r"\d{4}-\d{2}-\d{2}$", review) and review < dt.date.today().isoformat():
            report.add("CHECK", "metadata.review_by", f"{review} has passed: review the rule")
    report.passed("metadata", before)

    query = rule.get("query") if isinstance(rule.get("query"), str) else ""
    frequency = rule.get("frequency") if isinstance(rule.get("frequency"), str) else None
    tables = tables_in(query)
    report.add("INFO", "query", "reads " + (", ".join(tables) if tables else "no table found"))

    before = report.count()
    nrt = facts["nrt"]
    if frequency == nrt["frequency"]:
        cite = f"(Continuous (NRT) rules, {facts['source']})"
        rules = nrt["rules"]
        if has_comment(query):
            report.add("FAIL", "query", f"has a comment: {rules['no_comments']['fact']} {cite}")
        if re.search(r"\b(join|union|externaldata)\b", strip(query)):
            report.add("FAIL", "query", f"{rules['no_join_union_externaldata']['fact']} {cite}")
        if len(tables) > 1:
            report.add("FAIL", "query", f"reads {len(tables)} tables: {rules['one_table']['fact']} {cite}")
        for table in tables:
            if table not in nrt["defender_tables"] + nrt["sentinel_tables"]:
                report.add("FAIL", "query", f"{table} is not a table Continuous (NRT) frequency supports {cite}")
        if "EmailEvents" in tables:
            for column in nrt["email_events_excluded_columns"]:
                if word_in(column, strip(query)):
                    report.add("FAIL", "query", f"reads EmailEvents.{column}: "
                               f"{rules['email_events_columns']['fact']} {cite}")
    elif frequency in facts["lookback_by_frequency"]:
        lookback = facts["lookback_by_frequency"][frequency]["lookback"]
        report.add("INFO", "frequency", f"{frequency} runs with a {lookback} lookback ({facts['source']})")
        limit = lookback_hours(lookback)
        for hours in ago_hours(query):
            if hours > limit:
                report.add("CHECK", "query", f"filters back {hours:g} hours but the lookback is {lookback}: "
                           f"{facts['time_filter']['fact']} ({facts['time_filter']['source']})")
    report.passed("frequency", before)

    before = report.count()
    tail = output_part(query)
    if tail is not None:
        wanted = ["ReportId"] + (["DeviceId"] if any(t.startswith("Device") for t in tables) else [])
        if not any(word_in(c, tail) for c in facts["recommended_columns"]["time"]):
            wanted.insert(0, "Timestamp")
        missing = [c for c in wanted if not word_in(c, tail)]
        if missing:
            report.add("CHECK", "query", f"the output has no {', '.join(missing)}: Defender recommends them so "
                       f"alerts are scoped and linked to the event ({facts['source']})")
    alert = rule.get("alert") if isinstance(rule.get("alert"), dict) else {}
    columns = []
    mappings = alert.get("entity_mappings") if isinstance(alert.get("entity_mappings"), dict) else {}
    for group, items in mappings.items():
        for index, item in enumerate(items if isinstance(items, list) else []):
            for key, value in (item.items() if isinstance(item, dict) else []):
                if isinstance(key, str) and key.endswith("_column"):
                    columns.append((f"alert.entity_mappings.{group}[{index}].{key}", value))
    details = alert.get("custom_details") if isinstance(alert.get("custom_details"), dict) else {}
    columns += [(f"alert.custom_details.{key}", value) for key, value in details.items()]
    check_output_columns(columns, query, report)
    report.passed("output columns", before)

    before = report.count()
    mitre = alert.get("mitre") if isinstance(alert.get("mitre"), list) else []
    for index, item in enumerate(mitre):
        if not isinstance(item, dict):
            continue
        tactic = item.get("tactic")
        techniques_listed = item.get("techniques") if isinstance(item.get("techniques"), list) else []
        for technique in techniques_listed:
            name = technique.get("technique") if isinstance(technique, dict) else technique
            if not isinstance(name, str) or not TECHNIQUE.match(name):
                continue
            known = techniques.get(name.split(".")[0])
            if known and (not isinstance(tactic, str) or tactic not in known):
                report.add("CHECK", f"alert.mitre[{index}]", f"{name} sits under {', '.join(known)} in the "
                           f"Sentinel template validator's ATT&CK map, not {tactic}")
    report.passed("tactics match techniques", before)


# ---------------------------------------------------------------- Sentinel


def timespan_minutes(value, units: list[str]) -> float | None:
    """A template duration: .NET TimeSpan text ([d.]hh:mm[:ss]) or a number with m, h or d."""
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"(?:(\d+)\.)?(\d{1,2}):(\d{2})(?::(\d{2}))?", value.strip())
    if m:
        days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
        return days * 1440 + hours * 60 + minutes + seconds / 60
    m = re.fullmatch(r"(\d+)([a-z])", value.strip())
    if m and m.group(2) in units:
        return int(m.group(1)) * {"m": 1, "h": 60, "d": 1440}[m.group(2)]
    return None


def iso_minutes(value) -> float | None:
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value)
    if not m or value in ("P", "PT"):
        return None
    days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
    return days * 1440 + hours * 60 + minutes + seconds / 60


def show_minutes(minutes: float) -> str:
    if minutes % 1440 == 0:
        return f"{int(minutes // 1440)} day(s)"
    if minutes % 60 == 0:
        return f"{int(minutes // 60)} hour(s)"
    return f"{minutes:g} minute(s)"


def is_expression(value) -> bool:
    return isinstance(value, str) and value.startswith("[") and value.endswith("]") and not value.startswith("[[")


def check_sentinel_common(props: dict, names: dict, report: Report, rules: dict, limits: dict) -> None:
    """Checks shared by templates and ARM resources. `names` maps a concept to its property name."""
    query = props.get("query")
    before = report.count()
    if isinstance(query, str) and not is_expression(query):
        if not 1 <= len(query) <= 10000:
            report.add("FAIL", "query", f"is {len(query)} characters: {cite(limits['query'])}")
        if re.search(r"\b(search|union)\s+\*", strip(query)):
            report.add("FAIL", "query", f"uses search * or union *: {cite(limits['query'])}")
        tables = tables_in(query)
        report.add("INFO", "query", "reads " + (", ".join(tables) if tables else "no table found"))
    report.passed("query", before)

    before = report.count()
    mappings = props.get("entityMappings")
    columns = []
    identifiers = rules["entity_identifiers"]
    if mappings is not None and not isinstance(mappings, list):
        report.add("FAIL", "entityMappings",
                   f"must be a list of entity mappings, not {type(mappings).__name__}")
    if isinstance(mappings, list):
        low, high, field_low, field_high = rules["kinds"]["Scheduled"]["entityMappings"]["entity_mappings"]
        if not low <= len(mappings) <= high:
            report.add("FAIL", "entityMappings", f"has {len(mappings)} entries; the limit is {low} to {high}")
        for index, mapping in enumerate(mappings):
            where = f"entityMappings[{index}]"
            if not isinstance(mapping, dict):
                report.add("FAIL", where, "must be a mapping with entityType and fieldMappings")
                continue
            kind = mapping.get("entityType")
            fields = mapping.get("fieldMappings") if isinstance(mapping.get("fieldMappings"), list) else []
            if not isinstance(mapping.get("fieldMappings"), list):
                report.add("FAIL", f"{where}.fieldMappings",
                           "must be a list of identifier and columnName pairs")
            if not isinstance(kind, str) or kind not in identifiers:
                report.add("FAIL", where, f"entityType {kind!r} is not one of {', '.join(identifiers)}")
                continue
            if not field_low <= len(fields) <= field_high:
                report.add("FAIL", where, f"has {len(fields)} fieldMappings; the limit is {field_low} to {field_high}")
            used = []
            for field_index, field in enumerate(fields):
                fwhere = f"{where}.fieldMappings[{field_index}]"
                identifier = field.get("identifier") if isinstance(field, dict) else None
                column = field.get("columnName") if isinstance(field, dict) else None
                if identifier not in identifiers[kind]["identifiers"]:
                    report.add("FAIL", fwhere, f"{identifier!r} is not an identifier of {kind}: use one of "
                               f"{', '.join(identifiers[kind]['identifiers'])}")
                elif identifier in used:
                    report.add("FAIL", fwhere, f"{identifier} is mapped twice in one entity")
                used.append(identifier)
                if not isinstance(column, str) or not re.match(rules["column_pattern"], column) \
                        or len(column) > rules["column_max_length"]:
                    report.add("FAIL", fwhere, f"columnName {column!r} must start with a letter or underscore, "
                               f"hold only letters, digits and underscores, and be at most "
                               f"{rules['column_max_length']} characters")
                else:
                    columns.append((fwhere + ".columnName", column))
            combos = identifiers[kind]["required_one_of"]
            if combos and not any(all(i in used for i in combo) for combo in combos):
                report.add("FAIL", where, f"{kind} needs one of: " + "; ".join("+".join(c) for c in combos))
    report.passed("entity mappings", before)

    before = report.count()
    details = props.get("customDetails")
    spec = rules["kinds"]["Scheduled"]["customDetails"]
    if details is not None and not isinstance(details, dict):
        report.add("FAIL", "customDetails",
                   f"must be a mapping of key to column, not {type(details).__name__}")
    if isinstance(details, dict):
        if len(details) > spec["max_entries"]:
            report.add("FAIL", "customDetails", f"has {len(details)} entries; the limit is {spec['max_entries']}")
        for key, value in details.items():
            if len(str(key)) > spec["max_key_length"] or not re.match(spec["key_pattern"], str(key)):
                report.add("FAIL", f"customDetails.{key}", f"a key must start with a letter, hold only letters, "
                           f"digits and underscores, and be at most {spec['max_key_length']} characters")
            if not isinstance(value, str) or len(value) > spec["max_value_length"] \
                    or not re.match(spec["value_pattern"], value):
                report.add("FAIL", f"customDetails.{key}", f"{value!r} must be a column name: a letter or "
                           f"underscore first, then letters, digits and underscores")
            else:
                columns.append((f"customDetails.{key}", value))
    if isinstance(query, str) and not is_expression(query):
        check_output_columns(columns, query, report)
        for old in rules["old_entity_columns"]:
            mapped = any(column == old for _, column in columns)
            if word_in(old, strip(query)) and not mapped:
                report.add("FAIL", "query", f"returns {old}, an old entity column, with no entity mapping "
                           "for it: map it in entityMappings")
    report.passed("custom details", before)

    before = report.count()
    override = props.get("alertDetailsOverride")
    if override is not None and not isinstance(override, dict):
        report.add("FAIL", "alertDetailsOverride", f"must be a mapping, not {type(override).__name__}")
    if isinstance(override, dict):
        for key, spec in rules["nested"]["AlertDetailsOverride"].items():
            value = override.get(key)
            if not isinstance(value, str) or "max_length" not in spec or is_expression(value):
                continue
            if not spec.get("min_length", 0) <= len(value.strip() and value) <= spec["max_length"]:
                report.add("FAIL", f"alertDetailsOverride.{key}", f"must be 1 to {spec['max_length']} characters")
            found = PLACEHOLDER.findall(value)
            if len(found) > spec.get("max_placeholders", 99):
                report.add("FAIL", f"alertDetailsOverride.{key}", f"has {len(found)} {{{{column}}}} placeholders; "
                           f"the limit is {spec['max_placeholders']}")
            if isinstance(query, str) and not is_expression(query):
                check_output_columns([(f"alertDetailsOverride.{key}", c.strip()) for c in found], query, report)
    report.passed("alert details", before)

    before = report.count()
    tactics = props.get(names["tactics"]) or []
    techniques = props.get(names["techniques"]) or []
    table = rules["technique_tactics"]
    for name, value in ((names["tactics"], tactics), (names["techniques"], techniques)):
        if not isinstance(value, list):
            report.add("FAIL", name, f"must be a list, not {type(value).__name__}")
    tactics = [t for t in tactics if isinstance(t, str)] if isinstance(tactics, list) else []
    for technique in techniques if isinstance(techniques, list) else []:
        if not isinstance(technique, str) or not TECHNIQUE.match(technique):
            report.add("FAIL", names["techniques"], f"{technique!r} is not an ATT&CK technique id (T1234 or T1234.001)")
            continue
        known = table.get(technique.split(".")[0])
        if not known:
            report.add("FAIL", names["techniques"], f"{technique} is not in the template validator's ATT&CK map")
        elif not any(t in tactics for t in known):
            report.add("FAIL", names["techniques"], f"{technique} needs one of its tactics in {names['tactics']}: "
                       f"{', '.join(known)}")
    report.passed("tactics match techniques", before)


def check_template(rule: dict, report: Report) -> None:
    rules = ref("sentinel-template-rules.json")
    limits = ref("sentinel-limits.json")
    kind = rule.get("kind")
    before = report.count()
    if not isinstance(kind, str) or kind not in rules["kinds"]:
        report.add("FAIL", "kind", f"{kind!r} must be one of {', '.join(rules['kinds'])}")
        return
    spec = rules["kinds"][kind]
    for name, prop in spec.items():
        if prop["required"] and name not in rule:
            report.add("FAIL", name, "is required")
    unknown = [k for k in rule if k not in spec]
    for key in unknown:
        close = [n for n in spec if n.lower() == str(key).lower() or n.lower().startswith(str(key).lower()[:6])]
        if close:
            report.add("CHECK", repr(key),
                       f"the template validator does not read this key: did you mean {close[0]}?")
    if unknown:
        report.add("INFO", "keys", "not read by the template validator: " + ", ".join(map(repr, unknown)))
    if "id" in rule and not (isinstance(rule["id"], str) and GUID.match(rule["id"])):
        report.add("FAIL", "id", f"{rule['id']!r} must be a GUID")
    for name in ("name", "description", "version"):
        value, prop = rule.get(name), spec.get(name, {})
        if isinstance(value, str) and "max_length" in prop and len(value) > prop["max_length"]:
            report.add("FAIL", name, f"is {len(value)} characters; the limit is {prop['max_length']}")
    if "version" in rule and not re.match(rules["version_pattern"], str(rule["version"])):
        report.add("FAIL", "version", rules["messages"]["version"])
    enums = rules["enums"]
    if "severity" in rule and rule["severity"] not in enums["severity"]:
        report.add("FAIL", "severity", f"{rule['severity']!r} must be one of {', '.join(enums['severity'])}")
    listed = rule.get("tactics") or []
    for tactic in listed if isinstance(listed, list) else []:
        if tactic not in enums["tactics"]:
            report.add("FAIL", "tactics", f"{tactic!r} must be one of {', '.join(enums['tactics'])}")
    if "requiredDataConnectors" in rule and not isinstance(rule["requiredDataConnectors"], list):
        report.add("FAIL", "requiredDataConnectors", "must be a list (it may be empty)")
    grouping = rule.get("eventGroupingSettings")
    if grouping is not None and not isinstance(grouping, dict):
        report.add("FAIL", "eventGroupingSettings", "must be a mapping with aggregationKind")
    if isinstance(grouping, dict) and grouping.get("aggregationKind") not in enums["aggregationKind"]:
        report.add("FAIL", "eventGroupingSettings.aggregationKind",
                   f"must be one of {', '.join(enums['aggregationKind'])}")
    report.passed("properties", before)

    before = report.count()
    if kind == "Scheduled":
        low, high = (timespan_minutes(v, ["m", "h", "d"]) for v in spec["queryFrequency"]["timespan_range"])
        values = {}
        for name in ("queryFrequency", "queryPeriod"):
            minutes = timespan_minutes(rule.get(name), rules["timespan_units"])
            if name in rule and minutes is None:
                report.add("FAIL", name, f"{rule[name]!r} is not a duration: write a number with m, h or d "
                           "(5m, 1h, 14d) or d.hh:mm:ss")
            elif minutes is not None:
                values[name] = minutes
                if not low <= minutes <= high:
                    report.add("FAIL", name, f"is {show_minutes(minutes)}: {cite(limits['schedule_range'])}")
        if len(values) == 2:
            if values["queryPeriod"] < values["queryFrequency"]:
                report.add("FAIL", "queryPeriod", rules["messages"]["period_at_least_frequency"])
            if values["queryPeriod"] >= 2 * 1440 and values["queryFrequency"] < 60:
                report.add("FAIL", "queryFrequency", rules["messages"]["long_period_frequency"])
            report.add("INFO", "schedule", f"runs every {show_minutes(values['queryFrequency'])} over the last "
                       f"{show_minutes(values['queryPeriod'])}")
        if "triggerOperator" in rule and rule["triggerOperator"] not in enums["triggerOperator"]:
            report.add("FAIL", "triggerOperator", f"must be one of {', '.join(enums['triggerOperator'])}")
        threshold = rule.get("triggerThreshold")
        low_t, high_t = spec["triggerThreshold"]["range"]
        if "triggerThreshold" in rule and not (isinstance(threshold, int) and not isinstance(threshold, bool)
                                               and low_t <= threshold <= high_t):
            report.add("FAIL", "triggerThreshold", f"must be a whole number from {low_t} to {high_t}")
    else:
        report.add("INFO", "kind", f"NRT: {limits['nrt_rules_per_customer']['fact']} "
                   f"{cite(limits['nrt_alerts'])}")
    report.passed("schedule", before)

    check_sentinel_common(rule, {"tactics": "tactics", "techniques": "relevantTechniques"}, report, rules, limits)


def without_expressions(node, path: str, report: Report):
    """A copy with ARM expressions removed, each one noted as a CHECK."""
    if is_expression(node):
        report.add("CHECK", path, "an ARM expression: its value is known only at deployment, so it is not checked")
        return None
    if isinstance(node, dict):
        kept = {k: without_expressions(v, f"{path}.{k}", report) for k, v in node.items()}
        return {k: v for k, v in kept.items() if not is_expression(node[k])}
    if isinstance(node, list):
        kept = [without_expressions(v, f"{path}[{i}]", report) for i, v in enumerate(node)]
        return [v for v, original in zip(kept, node) if not is_expression(original)]
    return node


def check_arm(data: dict, report: Report) -> None:
    arm = ref("sentinel-arm-rules.json")
    rules = ref("sentinel-template-rules.json")
    limits = ref("sentinel-limits.json")
    resources = data.get("resources") if isinstance(data.get("resources"), list) else [data]
    rules_found = [r for r in resources if isinstance(r, dict) and str(r.get("type", "alertRules")).endswith("alertRules")]
    if not rules_found:
        report.add("FAIL", "resources", "no Microsoft.SecurityInsights/alertRules resource found")
        return
    report.add("INFO", "spec", f"checked against {arm['resource_type']} api-version {arm['api_version']} "
               f"({arm['source']})")
    for number, resource in enumerate(rules_found):
        prefix = f"alertRules[{number}]"
        kind = resource.get("kind")
        before = report.count()
        if not isinstance(kind, str) or kind not in arm["kinds"]:
            report.add("FAIL", f"{prefix}.kind", f"{kind!r} must be one of {', '.join(arm['kinds'])}")
            continue
        if kind not in arm["properties"]:
            report.add("INFO", f"{prefix}.kind", f"{kind} rules have no query; only Scheduled and NRT are checked")
            continue
        if not isinstance(resource.get("properties"), dict):
            report.add("FAIL", f"{prefix}.properties", "must be a mapping of the rule's properties")
        props = resource.get("properties") if isinstance(resource.get("properties"), dict) else {}
        schema = arm["properties"][kind]
        clean = without_expressions(props, f"{prefix}.properties", report)
        for where, message in validate(clean, schema):
            report.add("FAIL", f"{prefix}.properties.{where}".replace(".(top)", ""), message)
        known = schema.get("properties", {})
        for key in props:
            if key not in known:
                report.add("CHECK", f"{prefix}.properties.{key}", "is not a property in the REST API "
                           "specification: ARM may ignore or refuse it")
            elif known[key].get("read_only"):
                report.add("CHECK", f"{prefix}.properties.{key}", "is read-only: ARM sets it")
        report.passed(f"{prefix} properties", before)

        before = report.count()
        if kind == "Scheduled":
            values = {}
            for name in ("queryFrequency", "queryPeriod"):
                minutes = iso_minutes(clean.get(name))
                if name in clean and minutes is None:
                    report.add("FAIL", f"{prefix}.properties.{name}", f"{clean[name]!r} is not an ISO 8601 "
                               "duration (PT5M, PT1H, P1D)")
                elif minutes is not None:
                    values[name] = minutes
                    if not 5 <= minutes <= 14 * 1440:
                        report.add("FAIL", f"{prefix}.properties.{name}", f"is {show_minutes(minutes)}: "
                                   f"{cite(limits['schedule_range'])}")
            if len(values) == 2:
                if values["queryPeriod"] < values["queryFrequency"]:
                    report.add("FAIL", f"{prefix}.properties.queryPeriod", "the lookback is shorter than the "
                               f"interval: {cite(limits['lookback_at_least_interval'])}")
                if values["queryPeriod"] >= 2 * 1440 and values["queryFrequency"] < 60:
                    report.add("CHECK", f"{prefix}.properties.queryFrequency", "the Sentinel template validator "
                               f"refuses this: {rules['messages']['long_period_frequency']}")
        if "suppressionDuration" in clean and iso_minutes(clean["suppressionDuration"]) is None:
            report.add("FAIL", f"{prefix}.properties.suppressionDuration", "is not an ISO 8601 duration")
        report.passed(f"{prefix} schedule", before)
        check_sentinel_common(clean, {"tactics": "tactics", "techniques": "techniques"}, report, rules, limits)


# ---------------------------------------------------------------- entry


def detect(data) -> str | None:
    if not isinstance(data, dict):
        return None
    if "resources" in data or ("properties" in data and "kind" in data):
        return "sentinel-arm"
    if "display_name" in data or "alert" in data:
        return "xdr"
    if "queryFrequency" in data or "relevantTechniques" in data or "requiredDataConnectors" in data \
            or data.get("kind") in ("Scheduled", "NRT"):
        return "sentinel-yaml"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rule", help="the rule file (YAML or JSON)")
    parser.add_argument("--format", choices=["xdr", "sentinel-yaml", "sentinel-arm"],
                        help="the rule's layout (default: worked out from its keys)")
    args = parser.parse_args(argv)
    report = Report()
    try:
        text = read_text(args.rule)
        data = json.loads(text) if args.rule.endswith(".json") else load(text)
        if too_deep(data):
            raise ValueError(f"nested deeper than {MAX_DEPTH} levels")
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(one_line(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    fmt = args.format or detect(data)
    if fmt is None or not isinstance(data, dict):
        report.add("FAIL", "file", "cannot tell the layout from its keys: pass --format xdr, sentinel-yaml or "
                   "sentinel-arm")
        return report.emit()
    report.add("INFO", "format", fmt)
    {"xdr": check_xdr, "sentinel-yaml": check_template, "sentinel-arm": check_arm}[fmt](data, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
