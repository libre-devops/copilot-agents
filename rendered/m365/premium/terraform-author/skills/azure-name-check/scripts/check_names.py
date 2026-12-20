"""Check Azure resource names against Microsoft's naming rules and the house naming convention.

Usage:
  python check_names.py --type TYPE NAME [NAME ...]   one type, one or more names
  python check_names.py --file NAMES.txt               lines of "TYPE NAME" (spaces, tabs or a comma)
  python check_names.py --terraform PATH [PATH ...]    the name of each resource in .tf files or a folder
Options: --os windows|linux (virtual machines), --infix CODE, --outfix CODE (the region code).

TYPE is an azurerm resource type (azurerm_storage_account), an ARM type
(Microsoft.Storage/storageAccounts) or a convention asset name ("Storage Account").

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when nothing could be read.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hcl_lite import Block, HclError, parse, walk  # noqa: E402
from inputs import InputError, emit, read_text  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"


def load(name: str) -> dict:
    return json.loads((REFS / name).read_text(encoding="utf-8"))


MICROSOFT = load("microsoft-name-rules.json")
RESERVED = load("reserved-words.json")
HOUSE = load("house-convention.json")
MS_BY_TYPE = {e["type"].lower(): e for e in MICROSOFT["entries"]}
HOUSE_BY_KEY: dict[str, list[dict]] = {}
for _entry in HOUSE["azure_resources"]:
    for _key in [_entry["namespace"], _entry["asset"], *_entry.get("azurerm", [])]:
        HOUSE_BY_KEY.setdefault(_key.lower(), []).append(_entry)
NAME_ATTRIBUTES = HOUSE.get("azurerm_name_attributes", {})


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        line = f"{level} {where}: {message}"
        if line not in self.lines[level]:
            self.lines[level].append(line)

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                emit(line)
        emit("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


# ---------------------------------------------------------------- types


def resolve(type_name: str) -> tuple[dict | None, list[dict]]:
    """The Microsoft entry and the house entries for a type given in any of the three forms."""
    key = type_name.strip().lower()
    house = HOUSE_BY_KEY.get(key, [])
    namespace = house[0]["namespace"].lower() if house else key
    return MS_BY_TYPE.get(namespace), house


def suggest(type_name: str) -> str:
    keys = list(HOUSE_BY_KEY) + list(MS_BY_TYPE)
    close = difflib.get_close_matches(type_name.lower(), keys, n=1, cutoff=0.75)
    return f": did you mean {close[0]}?" if close else ""


# ---------------------------------------------------------------- Microsoft rules


RANGES = ("a-z", "A-Z", "0-9")


def plain(text: str) -> str:
    """Microsoft's Markdown cell as plain text: links, bold and line breaks removed."""
    text = re.sub(r"\[`?([^\]`]+)`?\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\s*<br\s*/?>\s*(<br\s*/?>\s*)?", " ", text)
    return text.replace("**", "").strip()


def in_class(ch: str, spec: str) -> bool:
    """A character set from the references: a-z, A-Z and 0-9 are ranges, every other character is itself."""
    rest = spec
    for r in RANGES:
        if r in rest:
            rest = rest.replace(r, "", 1)
            if r[0] <= ch <= r[2]:
                return True
    return ch in rest


def describe(spec: str) -> str:
    names = {
        "a-zA-Z0-9": "letters and numbers",
        "a-z0-9": "lower case letters and numbers",
        "a-zA-Z": "a letter",
        "a-z": "a lower case letter",
        "a-zA-Z0-9_": "a letter, number or underscore",
    }
    return names.get(spec, f"one of {spec!r}")


def length_limits(entry: dict, os_name: str | None) -> list[tuple[str, int | None, int | None]]:
    length = entry.get("length") or {}
    if "variants" in length:
        variants = length["variants"]
        if os_name and os_name in variants:
            return [(os_name, variants[os_name].get("min"), variants[os_name].get("max"))]
        return [(k, v.get("min"), v.get("max")) for k, v in variants.items()]
    return [("", length.get("min"), length.get("max"))]


def rule_problems(name: str, rules: list[dict]) -> list[str]:
    problems = []
    for rule in rules:
        if "allowed" in rule:
            bad = sorted(
                {
                    c
                    for c in name
                    if not in_class(c, rule["allowed"])
                    and not (rule.get("allow_non_ascii") and ord(c) > 127)
                    and unicodedata.category(c) not in rule.get("unicode_categories", [])
                }
            )
            if bad:
                extra = " and Unicode letters and digits" if rule.get("unicode_categories") else ""
                problems.append(f"{''.join(bad)!r} not allowed (allowed: {rule['allowed']}{extra})")
        if "forbid" in rule:
            bad = sorted({c for c in name if c in rule["forbid"]})
            if bad:
                problems.append(f"{''.join(bad)!r} not allowed")
        if rule.get("forbid_control") and any(unicodedata.category(c) == "Cc" for c in name):
            problems.append("control characters not allowed")
        if "equal" in rule and name not in rule["equal"]:
            problems.append(f"must be one of {rule['equal']}")
        if "not_equal" in rule and name.lower() in (w.lower() for w in rule["not_equal"]):
            problems.append(f"cannot be {name!r}")
        if "start" in rule and name and not in_class(name[0], rule["start"]):
            problems.append(f"must start with {describe(rule['start'])}")
        if "end" in rule and name and not in_class(name[-1], rule["end"]):
            problems.append(f"must end with {describe(rule['end'])}")
        if "not_start" in rule and name and in_class(name[0], rule["not_start"]):
            problems.append(f"cannot start with {name[0]!r}")
        if "not_end" in rule and name and in_class(name[-1], rule["not_end"]):
            problems.append(f"cannot end with {name[-1]!r}")
        if "not_contain" in rule and rule["not_contain"].lower() in name.lower():
            problems.append(f"cannot contain {rule['not_contain']!r}")
        if rule.get("not_all_digits") and name.isdigit():
            problems.append("cannot be all numbers")
        if "pattern" in rule and not re.search(rule["pattern"], name):
            problems.append(f"must be: {rule.get('meaning', rule['pattern'])}")
        if "pattern_forbid" in rule and re.search(rule["pattern_forbid"], name):
            problems.append(rule.get("meaning", f"matches {rule['pattern_forbid']}"))
    return problems


def check_microsoft(name: str, label: str, entry: dict, os_name: str | None, report: Report) -> None:
    where = f"{label} {name!r}"
    if entry.get("unparsed"):
        report.add(
            "CHECK", where, f'Microsoft\'s row for {entry["type"]} could not be read: "{entry["source_row"]}"'
        )
        return
    host = entry.get("table_limits_for") == "host name"
    if host and len(name) > entry["resource_name_max"]:
        report.add(
            "FAIL",
            where,
            f"{len(name)} characters, Microsoft allows {entry['resource_name_max']} for the resource name",
        )
    # For virtual machines the table limits apply to the host (computer) name, not the resource name.
    scope_note = " for the host name: set the computer name separately if it differs" if host else ""
    limits = length_limits(entry, os_name)
    failing = [
        (v, lo, hi)
        for v, lo, hi in limits
        if (lo is not None and len(name) < lo) or (hi is not None and len(name) > hi)
    ]
    for variant, lo, hi in failing:
        level = "FAIL" if len(failing) == len(limits) and not host else "CHECK"
        span = f"{lo if lo is not None else 1} to {hi}" if hi is not None else f"at least {lo}"
        report.add(
            level,
            where,
            f"{len(name)} characters, Microsoft allows {span}"
            + (f" for {variant}" if variant else "")
            + scope_note,
        )
    variants = {r.get("variant") for r in entry.get("rules", []) if r.get("variant")}
    common = [r for r in entry.get("rules", []) if not r.get("variant")]
    for problem in rule_problems(name, common):
        report.add(
            "CHECK" if host else "FAIL",
            where,
            f'{problem}{scope_note} [Microsoft: "{plain(entry["valid_characters"])}"]',
        )
    for variant in sorted(variants):
        if os_name and variant != os_name:
            continue
        rules = [r for r in entry["rules"] if r.get("variant") == variant]
        for problem in rule_problems(name, rules):
            report.add(
                "FAIL" if os_name and not host else "CHECK",
                where,
                f"{problem} for {variant}" + scope_note + ("" if os_name else ": pass --os to say which"),
            )
    if entry.get("note") and not host:
        report.add("INFO", where, f'Microsoft\'s note: "{entry["note"]}"')
    if "#" in name:
        report.add("FAIL", where, f"contains '#': \"{MICROSOFT['general'][-1]}\"")
    for sentence in entry.get("unchecked", []):
        report.add("CHECK", where, f'not checked by script, confirm by hand: "{plain(sentence)}"')
    if str(entry.get("scope", "")).lower().startswith("global"):
        report.add(
            "INFO",
            where,
            f"scope {entry['scope']}: the name must be free across Azure, which only Azure can confirm",
        )


def check_reserved(name: str, label: str, entry: dict | None, report: Report) -> None:
    where = f"{label} {name!r}"
    endpoint = bool(entry and str(entry.get("scope", "")).lower().startswith("global"))
    level = "FAIL" if endpoint else "CHECK"
    tail = "" if endpoint else " (applies when the resource has an accessible endpoint)"
    upper = name.upper()
    for word in RESERVED["substring"]:
        if word in upper:
            report.add(level, where, f"contains the reserved word {word}{tail}")
    for word in RESERVED["start"]:
        if upper.startswith(word):
            report.add(level, where, f"starts with the reserved word {word}{tail}")
    segments = set(re.split(r"[-_.]", upper))
    for word in RESERVED["whole_word"]:
        if upper == word:
            report.add(level, where, f"is the reserved word {word}{tail}")
        elif word in segments:
            report.add("CHECK", where, f"has {word}, a reserved word, as a whole part of the name")


# ---------------------------------------------------------------- house convention


def house_pattern(entry: dict, infix: str | None, outfix: str | None) -> str:
    pattern = entry["pattern"]
    if infix:
        pattern = pattern.replace("[a-z]{2,4}", re.escape(infix), 1)
    if outfix:
        pattern = pattern.replace("[a-z]{2,3}", re.escape(outfix), 1)
    return pattern


def check_house(
    name: str,
    label: str,
    entries: list[dict],
    os_name: str | None,
    infix: str | None,
    outfix: str | None,
    report: Report,
) -> None:
    where = f"{label} {name!r}"
    chosen = entries
    if os_name:
        chosen = [e for e in entries if f"({os_name})" in e["asset"].lower()] or entries
    if any(re.fullmatch(house_pattern(e, infix, outfix), name) for e in chosen):
        return
    entry = chosen[0]
    hints = []
    if not name.startswith(entry["abbr"]):
        hints.append(f"it should start with {entry['abbr']!r}")
    if name != name.lower():
        hints.append("it should be lower case")
    if any(re.fullmatch(e["pattern"], name) for e in chosen):
        given = ", ".join(f"{k} {v!r}" for k, v in (("infix", infix), ("outfix", outfix)) if v)
        hints.append(f"it follows the construct but not with {given}")
    else:
        stages = HOUSE["tokens"].get("suffix", {}).get("values", [])
        parts = re.split(r"-", name)
        if "-" in entry["construct"] and stages and not any(p in stages for p in parts):
            hints.append(f"no environment stage from {stages}")
    hint = f" ({'; '.join(hints)})" if hints else ""
    report.add(
        "FAIL",
        where,
        f"does not follow the convention {entry['construct']}, for example {entry['example']!r}{hint}",
    )


# ---------------------------------------------------------------- inputs


MAX_NAME_LINE = 1_000


def from_file(path: Path, report: Report) -> list[tuple[str, str, str]]:
    found = []
    try:
        text = read_text(path)
    except (OSError, InputError) as exc:
        report.add("FAIL", path.name, f"cannot read it: {exc}")
        return found
    for number, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if len(line) > MAX_NAME_LINE:
            report.add("FAIL", f"{path.name}:{number}", f"longer than {MAX_NAME_LINE} characters: not a name")
            continue
        parts = [p.strip() for p in re.split(r"\s*,\s*|\t", line) if p.strip()]
        if len(parts) < 2:
            parts = line.rsplit(None, 1)
        if len(parts) >= 2:
            found.append((parts[0], parts[-1], f"{path.name}:{number}"))
        else:
            found.append(("", line, f"{path.name}:{number}"))
    return found


def from_terraform(paths: list[str], report: Report) -> list[tuple[str, str, str]]:
    found = []
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        files.extend(sorted(p.glob("*.tf")) if p.is_dir() else [p])
    for f in files:
        try:
            items = parse(read_text(f), f.name)
        except (OSError, HclError, InputError) as exc:
            report.add("FAIL", f.name, f"cannot read it: {exc}")
            continue
        except RecursionError:
            report.add("FAIL", f.name, "cannot read it: blocks or expressions nest too deeply")
            continue
        for block in walk(items):
            if not isinstance(block, Block) or block.type != "resource" or len(block.labels) != 2:
                continue
            type_name = block.labels[0]
            attr = block.attrs().get(NAME_ATTRIBUTES.get(type_name, "name"))
            if attr is None:
                continue
            label = f"{f.name}:{attr.line} {type_name}.{block.labels[1]}"
            expr = attr.expr.strip()
            literal = re.fullmatch(r'"((?:[^"\\$%]|\\.)*)"', expr)
            if literal:
                found.append((type_name, literal.group(1), label))
                continue
            prefix = re.match(r'"([^"$%]*)\$\{', expr)
            entries = resolve(type_name)[1]
            if prefix and prefix.group(1) and entries:
                abbr = entries[0]["abbr"]
                if not (prefix.group(1).startswith(abbr) or abbr.startswith(prefix.group(1))):
                    report.add(
                        "FAIL",
                        label,
                        f"the name starts {prefix.group(1)!r}, the convention starts "
                        f"{abbr!r} ({entries[0]['construct']})",
                    )
                    continue
            report.add(
                "CHECK",
                label,
                f"the name is built from expressions ({expr}): run again with the resolved name",
            )
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="names to check (with --type)")
    parser.add_argument("--type", help="the resource type of the names")
    parser.add_argument("--file", help="a file of TYPE NAME lines")
    parser.add_argument("--terraform", nargs="+", help=".tf files or a module folder")
    parser.add_argument(
        "--os", choices=["windows", "linux"], help="the operating system, for virtual machines"
    )
    parser.add_argument("--infix", help="the product code the names must carry")
    parser.add_argument("--outfix", help="the region code the names must carry")
    args = parser.parse_args(argv)
    report = Report()
    items: list[tuple[str, str, str]] = []
    if args.names:
        if not args.type:
            parser.error("--type is needed with names")
        items += [(args.type, n, args.type) for n in args.names]
    if args.file:
        items += from_file(Path(args.file), report)
    if args.terraform:
        items += from_terraform(args.terraform, report)
    if not items and not report.count():
        report.add("FAIL", "input", "nothing to check: give --type and names, --file or --terraform")
        report.emit()
        return 2
    report.add(
        "INFO",
        "sources",
        f"Microsoft naming rules read {MICROSOFT['read']} (page updated "
        f"{MICROSOFT.get('page_updated')}); convention read {HOUSE['read']}",
    )
    ms_before = report.count()
    house_lines: list[tuple] = []
    for type_name, name, label in items:
        if not type_name:
            report.add("FAIL", label, "no type: write TYPE NAME")
            continue
        entry, house = resolve(type_name)
        if entry is None and not house:
            report.add("FAIL", label, f"{type_name!r} is not a known type{suggest(type_name)}")
            continue
        where = label if label != type_name else type_name
        if entry is None:
            report.add("CHECK", f"{where} {name!r}", f"no Microsoft naming row for {house[0]['namespace']}")
        else:
            check_microsoft(name, where, entry, args.os, report)
            check_reserved(name, where, entry, report)
        house_lines.append((name, where, house))
    report.passed("Microsoft rules", ms_before)
    house_before = report.count()
    for name, where, house in house_lines:
        if house:
            check_house(name, where, house, args.os, args.infix, args.outfix, report)
        else:
            report.add("INFO", f"{where} {name!r}", "the convention has no entry for this type")
    report.passed("convention", house_before)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
