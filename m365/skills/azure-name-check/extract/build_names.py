#!/usr/bin/env python3
"""Build the naming references azure-name-check reads.

Writes three files in references/:

- microsoft-name-rules.json: every row of Microsoft's "Naming rules and restrictions for Azure
  resources" page (scope, length, valid characters), with the valid characters text kept as
  written and translated into rules the check can apply. A sentence this script cannot translate
  is kept under "unchecked", never guessed.
- reserved-words.json: the words "Resolve errors for reserved resource names" lists.
- house-convention.json: the house naming convention, published as JSON (prefix, construct,
  pattern, length and the azurerm types for each resource).

Both Microsoft pages are read from the public MicrosoftDocs/azure-docs repository (CC BY 4.0: the
text is quoted with attribution and translated into rules). The convention is MIT. Each file
records its source, licence, read date and the sha256 of what was read.

Usage (network needed, from the skill folder):
    python extract/build_names.py [--read-date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

DOCS = "https://raw.githubusercontent.com/MicrosoftDocs/azure-docs/main/articles/azure-resource-manager"
RULES_URL = f"{DOCS}/management/resource-name-rules.md"
RULES_PAGE = "https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules"
RESERVED_URL = f"{DOCS}/troubleshooting/error-reserved-resource-name.md"
RESERVED_PAGE = "https://learn.microsoft.com/en-us/azure/azure-resource-manager/troubleshooting/error-reserved-resource-name"
HOUSE_URL = "https://libredevops.org/standards/azure-naming.json"
HOUSE_PAGE = "https://libredevops.org/docs/documents/azure-naming-convention"
CC_BY = "CC BY 4.0 (MicrosoftDocs/azure-docs)"
REFS = Path(__file__).resolve().parent.parent / "references"

# Character sets are written as strings in which a-z, A-Z and 0-9 are ranges and every other
# character stands for itself.
ALNUM = "a-zA-Z0-9"
CLASS_WORDS = {
    "alphanumerics": ALNUM, "alphanumeric": ALNUM, "letters and numbers": ALNUM,
    "letters or digits": ALNUM, "lowercase letters": "a-z", "uppercase letters": "A-Z",
    "letters": "a-zA-Z", "numbers": "0-9", "digits": "0-9", "hyphens": "-", "hyphen": "-",
    "underscores": "_", "underscore": "_", "periods": ".", "period": ".", "parentheses": "()",
    "spaces": " ", "slashes": "/",
}
# The class a sentence such as "Start with a letter" names.
EDGE_WORDS = {
    "alphanumeric": ALNUM, "letter or number": ALNUM, "a letter or number": ALNUM,
    "letter": "a-zA-Z", "a letter": "a-zA-Z", "lowercase letter": "a-z", "a lowercase letter": "a-z",
    "lowercase letter or number": "a-z0-9", "alphanumeric or underscore": ALNUM + "_",
    "letter, number, or underscore": ALNUM + "_", "a letter, number, or underscore": ALNUM + "_",
}
# .NET UnicodeCategory names and the Unicode general category each one is.
UNICODE_CATEGORIES = {"uppercaseletter": "Lu", "lowercaseletter": "Ll", "titlecaseletter": "Lt",
                      "modifierletter": "Lm", "otherletter": "Lo", "decimaldigitnumber": "Nd"}
CHAR_WORDS = {"hyphen": "-", "hyphens": "-", "period": ".", "periods": ".", "space": " ",
              "spaces": " ", "underscore": "_", "underscores": "_", "number": "0-9", "numbers": "0-9",
              "`.`": "."}


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "azure-name-rules-extractor"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def cells(line: str) -> list[str]:
    """Split a Markdown table row on | outside backticks; \\| is a literal bar."""
    out, cur, tick = [], "", False
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if c == "`":
            tick = not tick
        if c == "|" and not tick:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    out.append(cur.strip())
    return out[1:-1] if len(out) > 2 else out


def parse_length(text: str) -> dict:
    found = re.findall(r"(\d+)\s*-\s*(\d+)(?:\s*\((\w+)\))?", text)
    if not found:
        single = re.fullmatch(r"\s*(\d+)\s*", re.split(r"<br", text)[0])
        return {"max": int(single.group(1))} if single else {}
    if len(found) == 1 and not found[0][2]:
        return {"min": int(found[0][0]), "max": int(found[0][1])}
    return {"variants": {(q or "default").lower(): {"min": int(a), "max": int(b)} for a, b, q in found}}


def edge_class(words: str) -> str | None:
    return EDGE_WORDS.get(words.strip().removeprefix("with ").strip())


def char_set(words: str) -> str | None:
    chars = ""
    for word in re.split(r",\s*or\s+|,\s*|\s+or\s+|\s+and\s+", words.strip()):
        word = word.strip().removeprefix("a ").strip()
        if word not in CHAR_WORDS:
            return None
        chars += CHAR_WORDS[word]
    return chars or None


def translate_sentence(sentence: str) -> list[dict] | None:
    """One constraint sentence into rules, or None when it is not understood."""
    s = sentence.strip().rstrip(".").lower().replace("alphnumeric", "alphanumeric")
    s = s.replace("can't start with or end with", "can't start or end with")
    s = s.replace("can't end in", "can't end with")
    m = re.fullmatch(r"(?:start|must begin) and end with (.+)", s)
    if m and edge_class(m.group(1)):
        c = edge_class(m.group(1))
        return [{"start": c}, {"end": c}]
    m = re.fullmatch(r"start and end with alphanumeric; can't be all numbers", s)
    if m:
        return [{"start": ALNUM}, {"end": ALNUM}, {"not_all_digits": True}]
    m = re.fullmatch(r"start (?:with )?(.+?)(?: and |; )end (?:with )?(.+)", s)
    if m and edge_class(m.group(1)) and edge_class(m.group(2)):
        return [{"start": edge_class(m.group(1))}, {"end": edge_class(m.group(2))}]
    m = re.fullmatch(r"start (?:with )?(.+)", s)
    if m and edge_class(m.group(1)):
        return [{"start": edge_class(m.group(1))}]
    m = re.fullmatch(r"end with (.+)", s)
    if m and edge_class(m.group(1)):
        return [{"end": edge_class(m.group(1))}]
    m = re.fullmatch(r"can't start or end with (.+)", s)
    if m and char_set(m.group(1)):
        return [{"not_start": char_set(m.group(1))}, {"not_end": char_set(m.group(1))}]
    m = re.fullmatch(r"can't end with (?:a )?(.+)", s)
    if m and char_set(m.group(1)):
        return [{"not_end": char_set(m.group(1))}]
    m = re.fullmatch(r"can't start with (?:a )?(.+)", s)
    if m and char_set(m.group(1)):
        return [{"not_start": char_set(m.group(1))}]
    if re.fullmatch(r"(can't use|can't contain) consecutive hyphens"
                    r"|consecutive hyphens (not|aren't) allowed", s):
        return [{"not_contain": "--"}]
    if s == "can't contain a sequence of more than two hyphens":
        return [{"not_contain": "---"}]
    if s in ("can't use underscores", "underscores aren't supported"):
        return [{"forbid": "_"}]
    if s == "note: a period/dot (.) is not allowed in the profile name":
        return [{"forbid": "."}]
    m = re.fullmatch(r"can't contain `([^`]+)`", s)
    if m:
        return [{"not_contain": m.group(1)}]
    m = re.fullmatch(r"each hyphen( and underscore)? must be preceded and followed by an "
                     r"alphanumeric character", s)
    if m:
        chars = "-_" if m.group(1) else "-"
        return [{"pattern_forbid": f"(^|[^{ALNUM}])[{re.escape(chars)}]|[{re.escape(chars)}]([^{ALNUM}]|$)",
                 "meaning": sentence.strip()}]
    if s == "note: a period/dot (`.`) must be followed by an alphanumeric character":
        return [{"pattern_forbid": rf"\.([^{ALNUM}]|$)", "meaning": sentence.strip()}]
    m = re.fullmatch(r"volume can't be named `(\w+)` or `(\w+)`", s)
    if m:
        return [{"not_equal": [m.group(1), m.group(2)]}]
    m = re.fullmatch(r"the following words can't be used on their own as the name: (.+)", s)
    if m:
        return [{"not_equal": re.findall(r"`([^`]+)`", m.group(1))}]
    if s.startswith("can't contain [reserved words]"):
        return [{"reserved_words": True}]
    m = re.fullmatch(r"valid characters are members of the following categories in \[unicodecategory\]"
                     r"\([^)]*\):(.+)", s)
    if m:
        names = re.findall(r"\*\*(\w+)\*\*", m.group(1))
        if names and all(n in UNICODE_CATEGORIES for n in names):
            return [{"unicode_categories": [UNICODE_CATEGORIES[n] for n in names]}]
    if s.startswith("resource name can't use"):
        rules, leftover = translate_allowed(sentence.strip())
        return None if leftover else rules
    m = re.fullmatch(r"(windows|linux) virtual machines can't (include periods or )?end with (.+)", s)
    if m and char_set(m.group(3)):
        rules = [{"not_end": char_set(m.group(3)), "variant": m.group(1)}]
        if m.group(2):
            rules.append({"forbid": ".", "variant": m.group(1)})
        return rules
    return None


def translate_allowed(first: str) -> tuple[list[dict], list[str]]:
    """The first part of Valid Characters: what may appear. Returns (rules, sentences not understood)."""
    text = first.strip()
    # A stray "n" before the text is a typo on the page (a lost line break): drop it.
    text = re.sub(r"^n(?=[A-Z][a-z])", "", text)
    leftover: list[str] = []
    if re.match(r"numbers and periods<br\s*/?>", text, re.I):
        leftover.append(re.split(r"<br\s*/?>", text, maxsplit=1)[1].strip())
        text = "Numbers and periods"
    low = text.lower().rstrip(".")
    m = re.fullmatch(r"(?:resource name )?can't (?:use|contain):?\s*(?:<br>)?\s*`([^`]+)`"
                     r"(?:\s*or (control characters|space))?\.?", text, re.I)
    if m:
        rule = {"forbid": m.group(1).replace("\\\\", "\\")}
        if (m.group(2) or "").lower() == "space":
            rule["forbid"] += " "
        elif m.group(2):
            rule["forbid_control"] = True
        return [rule], leftover
    m = re.fullmatch(r"can't use spaces, control characters, or these characters:\s*<br>\s*`([^`]+)`",
                     text, re.I)
    if m:
        return [{"forbid": m.group(1).replace(" ", "") + " ", "forbid_control": True}], leftover
    m = re.fullmatch(r"must be `([^`]+)`\.?|should always be \*\*([^*]+)\*\*\.?", text, re.I)
    if m:
        return [{"equal": [m.group(1) or m.group(2)]}], leftover
    m = re.fullmatch(r"use one of:((?:<br>`[^`]+`)+)", text, re.I)
    if m:
        return [{"equal": re.findall(r"`([^`]+)`", m.group(1))}], leftover
    if low in ("display name can contain any characters", "all characters",
               "any url characters and case sensitive"):
        return [], leftover
    if re.fullmatch(r"underscores, hyphens, periods, parentheses, and letters or digits as defined by "
                     r"the \[`char\.isletterordigit`\]\([^)]*\) function", low):
        return [{"allowed": "_-.()", "letter_or_digit": True}], leftover
    if low == "alphanumeric, hyphens, and unicode characters that can be mapped to punycode":
        return [{"allowed": ALNUM + "-", "allow_non_ascii": True}], leftover
    if low == "must be a globally unique identifier (guid)":
        return [{"pattern": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
                 "meaning": text}], leftover
    low = re.sub(r"^(only (.+) are valid|datastore name consists only of (.+))$", r"\2\3", low)
    low = low.replace("a period/dot (`.`)", "periods").replace("alphanumeric,", "alphanumerics,")
    words = [w.strip() for w in re.split(r",\s*(?:and\s+)?|\s+and\s+|\s+or\s+", low) if w.strip()]
    allowed = ""
    for word in words:
        if word not in CLASS_WORDS:
            return [], [first.strip()]
        allowed += CLASS_WORDS[word]
    return [{"allowed": allowed}], leftover


HOST_NAME = re.compile(r"The restrictions in the preceding table are for the host name\. "
                       r"The actual resource name can have up to (\d+) characters\.")


def attach_note(entries: list[dict], namespace: str | None, note: str) -> None:
    """Give a note under a table to the rows of that table that point to it."""
    for entry in entries:
        if entry["type"].startswith(f"{namespace}/") and "note below" in entry["source_row"].lower():
            entry["note"] = note
            host = HOST_NAME.search(note)
            if host and "virtualmachine" in entry["type"].lower():
                entry["table_limits_for"] = "host name"
                entry["resource_name_max"] = int(host.group(1))


def microsoft_rules(raw: bytes, read: str) -> dict:
    text = raw.decode("utf-8")
    updated = re.search(r"^ms\.date:\s*(\S+)", text, re.M)
    namespace = None
    entries = []
    note: list[str] | None = None
    for line in text.splitlines() + [""]:
        if note is not None:
            if line.startswith(">"):
                note.append(line.lstrip("> ").strip())
                continue
            attach_note(entries, namespace, " ".join(x for x in note if x))
            note = None
        heading = re.match(r"^## (Microsoft\.\w+)\s*$", line)
        if heading:
            namespace = heading.group(1)
            continue
        if namespace and line.strip() == "> [!NOTE]":
            note = []
            continue
        if not namespace or not line.startswith("> |"):
            continue
        row = cells(line[2:])
        if not row or row[0] in ("Entity", "---") or set(row[0]) <= set("- "):
            continue
        entry = {"type": f"{namespace}/" + re.sub(r"\s*/\s*", "/", row[0]), "source_row": " | ".join(row)}
        if len(row) != 4:
            entry["unparsed"] = "the row does not have four cells on the page"
            entries.append(entry)
            continue
        entity, scope, length, chars = row
        entry.update({"scope": scope, "length": parse_length(length), "valid_characters": chars})
        parts = re.split(r"<br\s*/?>\s*<br\s*/?>", chars)
        rules, unchecked = translate_allowed(parts[0])
        for part in parts[1:]:
            for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", part.strip()):
                if not sentence:
                    continue
                translated = translate_sentence(sentence)
                if translated is None:
                    unchecked.append(sentence)
                else:
                    rules.extend(translated)
        categories = [c for r in rules for c in r.pop("unicode_categories", [])]
        rules = [r for r in rules if r]
        for rule in rules:
            if rule.pop("letter_or_digit", False):
                rule["unicode_categories"] = categories
        entry["rules"] = rules
        if unchecked:
            entry["unchecked"] = unchecked
        entries.append(entry)
    if len(entries) < 300:
        raise SystemExit(f"only {len(entries)} rows read: the page has changed shape")
    return {
        "name": "Naming rules and restrictions for Azure resources",
        "page": RULES_PAGE, "source": RULES_URL, "licence": CC_BY,
        "page_updated": updated.group(1) if updated else None, "read": read,
        "sha256": hashlib.sha256(raw).hexdigest(), "extracted_by": "extract/build_names.py",
        "general": [sentence for sentence in (
            "Resource and resource group names are case-insensitive unless specifically noted in the "
            "**Valid Characters** column.",
            "Don't use `#` in a resource name since this interferes with URL parsing during Azure "
            "Resource Manager requests.") if sentence in text],
        "note": ("Names are case-insensitive unless the valid characters say otherwise. "
                 "valid_characters is quoted from the page; rules is this extract's translation; "
                 "unchecked holds what it could not translate."),
        "entries": entries,
    }


def reserved_words(raw: bytes, read: str) -> dict:
    text = raw.decode("utf-8")
    reserved = text.split("The following words are reserved:")[1].split("The following words")[0]
    substring = text.split("can't be used as either a whole word or a substring")[1]
    substring = substring.split("The following word")[0]
    start = text.split("can't be used at the start of a resource name")[1].split("## Solution")[0]
    words = {k: re.findall(r"^- (\S+)\s*$", v, re.M) for k, v in
             (("whole_word", reserved), ("substring", substring), ("start", start))}
    if not all(words.values()):
        raise SystemExit("a reserved word list is empty: the page has changed shape")
    applies = re.search(r"Resources with an accessible endpoint[^.]+\.", text)
    return {
        "name": "Reserved resource names", "page": RESERVED_PAGE, "source": RESERVED_URL,
        "licence": CC_BY, "read": read, "sha256": hashlib.sha256(raw).hexdigest(),
        "extracted_by": "extract/build_names.py",
        "applies_to": applies.group(0) if applies else None,
        **words,
    }


def house(raw: bytes, read: str) -> dict:
    data = json.loads(raw)
    if not data.get("azure_resources"):
        raise SystemExit("the convention has no azure_resources: it has changed shape")
    for entry in data["azure_resources"]:
        re.compile(entry["pattern"])
    return {
        "name": data.get("name"), "page": HOUSE_PAGE, "source": HOUSE_URL, "licence": "MIT",
        "read": read, "sha256": hashlib.sha256(raw).hexdigest(), "extracted_by": "extract/build_names.py",
        "tokens": data["tokens"], "azurerm_name_attributes": data.get("azurerm_name_attributes", {}),
        "azure_resources": data["azure_resources"],
    }


def write(name: str, data: dict) -> None:
    path = REFS / name
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path} ({path.stat().st_size} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    rules = microsoft_rules(fetch(RULES_URL), args.read_date)
    write("microsoft-name-rules.json", rules)
    write("reserved-words.json", reserved_words(fetch(RESERVED_URL), args.read_date))
    write("house-convention.json", house(fetch(HOUSE_URL), args.read_date))
    rows = rules["entries"]
    partial = sum(1 for e in rows if e.get("unchecked") or e.get("unparsed"))
    print(f"{len(rows)} Microsoft rows, {partial} with a sentence left unchecked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
