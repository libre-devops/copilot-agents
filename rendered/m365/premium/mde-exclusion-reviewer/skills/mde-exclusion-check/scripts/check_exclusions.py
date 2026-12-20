"""Check Microsoft Defender exclusions against Microsoft's published lists and rules.

Usage: python check_exclusions.py FILE [--platform windows|linux|macos] [--today YYYY-MM-DD]

FILE holds the exclusions in one of these forms:
- CSV with a header: type, value, and optionally platform, owner, review_date, justification, workload;
- JSON: a list of objects with the same keys;
- Get-MpPreference output (ExclusionPath, ExclusionExtension and ExclusionProcess lines);
- plain lines: TYPE VALUE, where TYPE is path, file, folder, extension, process or contextual.

Checks each exclusion against the never-exclude folders, extensions and processes, the form rules
(full paths, image names, extensions), wildcards and environment variables as LocalSystem resolves
them, contextual exclusion syntax, the automatic Windows Server role exclusions, and the record
(owner, review date, justification). Prints the blast radius of each exclusion as INFO.

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when the file cannot be read.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "references"
RULES = json.loads((REFS / "exclusion-rules.json").read_text(encoding="utf-8"))
CITED = RULES["rules"]
VARIABLES = RULES["system_variables"]
GROUPS = [
    "never-exclude lists",
    "form and scope",
    "wildcards and variables",
    "contextual syntax",
    "server roles",
    "record",
]
TYPES = {
    "path": "path",
    "file": "path",
    "folder": "path",
    "extension": "extension",
    "process": "process",
    "contextual": "contextual",
    "exclusionpath": "path",
    "exclusionextension": "extension",
    "exclusionprocess": "process",
}
PLACEHOLDER = re.compile(r"<[^>]+>|contoso")
SEP = re.compile(r"[\\/]")


def cite(rule: str) -> str:
    """The Microsoft Learn page and section that hold a rule. The rule itself, in our words, is in
    references/exclusion-rules.json."""
    held = CITED[rule]
    return f" [Learn, {RULES['sources'][held['source']]['short']}: {held['section']}]"


class Report:
    """Findings in a fixed order (FAIL, CHECK, INFO), then the groups that found nothing."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.dirty: set[str] = set()

    def add(self, level: str, group: str | None, where: str, message: str) -> None:
        line = f"{level} {where}: {message}"
        if line not in self.lines[level]:
            self.lines[level].append(line)
        if group and level != "INFO":
            self.dirty.add(group)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        clean = [g for g in GROUPS if g not in self.dirty]
        print("Passes: " + (", ".join(clean) if clean else "none"))
        return 1 if self.lines["FAIL"] else 0


@dataclass
class Exclusion:
    number: int
    type: str
    value: str
    platform: str | None
    owner: str | None = None
    review: str | None = None
    justification: str | None = None
    workload: str | None = None

    @property
    def where(self) -> str:
        return f"{self.number} {self.type} {self.value}"


# ---------------------------------------------------------------- reading


def read(path: Path, platform: str | None) -> tuple[list[Exclusion], bool]:
    """The exclusions, and whether the input carries record fields."""
    text = path.read_text(encoding="utf-8-sig")
    stripped = text.lstrip()
    rows: list[dict] = []
    structured = False
    if stripped.startswith("["):
        rows = json.loads(text)
        structured = True
    elif re.match(r"(?i)\s*\"?type\"?\s*,", stripped):
        rows = list(csv.DictReader(io.StringIO(stripped)))
        structured = True
    elif re.search(r"(?im)^\s*Exclusion(Path|Extension|Process)\s*:", text):
        for m in re.finditer(r"(?im)^\s*(Exclusion(?:Path|Extension|Process))\s*:\s*\{?(.*?)\}?\s*$", text):
            for value in (v.strip() for v in m.group(2).split(",")):
                if value and value != "...":
                    rows.append({"type": m.group(1), "value": value})
    else:
        for line in text.splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                kind, _, value = line.strip().partition(" ")
                rows.append({"type": kind, "value": value.strip()})
    found = []
    for n, row in enumerate(rows, 1):
        row = {str(k).strip().lower(): (str(v).strip() if v is not None else "") for k, v in row.items()}
        kind = TYPES.get(row.get("type", "").lower())
        value = row.get("value", "")
        if not kind:
            kind = "extension" if re.fullmatch(r"\.?[\w.]+", value) and "." in value else "path"
        if "\\:{" in value or re.search(r":\{[^}]*\}$", value):
            kind = "contextual"
        found.append(
            Exclusion(
                n,
                kind,
                value,
                (row.get("platform") or platform or "").lower() or None,
                row.get("owner") or None,
                row.get("review_date") or row.get("review") or None,
                row.get("justification") or row.get("reason") or row.get("evidence") or None,
                row.get("workload") or None,
            )
        )
    return found, structured


def platform_of(ex: Exclusion) -> str | None:
    if ex.platform in ("windows", "linux", "macos"):
        return ex.platform
    if "\\" in ex.value or re.match(r"[A-Za-z*?]:", ex.value) or "%" in ex.value:
        return "windows"
    if ex.value.startswith("/"):
        return "linux"
    return None


# ---------------------------------------------------------------- paths


def expand(value: str) -> str:
    def swap(m: re.Match) -> str:
        known = VARIABLES.get(m.group(0).upper())
        return known["resolves_to"] if known else m.group(0)

    return re.sub(r"%[^%\\/]+%", swap, value)


def normalise(value: str, windows: bool) -> list[str]:
    """Path segments, lower case, variables expanded, a trailing separator or separator-star dropped."""
    v = expand(value).lower() if windows else value
    v = re.sub(r"[\\/]+\*?$", "", v) if len(v) > 1 else ("" if v == "/" else v)
    return SEP.split(v) if v else [""]


def pattern(segments: list[str], placeholders: bool = True) -> re.Pattern:
    """A regex for a path. Placeholders (`<version>`, Contoso) stand for any name in Microsoft's
    entries only, never in the exclusion under review."""
    parts = []
    for seg in segments:
        out = ""
        i = 0
        while i < len(seg):
            m = PLACEHOLDER.match(seg, i) if placeholders else None
            if m:
                out += r"[^\\/]+"
                i = m.end()
            elif seg[i] == "*":
                out += r"[^\\/]*"
                i += 1
            elif seg[i] == "?":
                out += r"[^\\/]"
                i += 1
            else:
                out += re.escape(seg[i])
                i += 1
        parts.append(out)
    return re.compile(r"[\\/]".join(parts), re.I)


def sample(segments: list[str]) -> list[str]:
    return [PLACEHOLDER.sub("sample", s) for s in segments]


def relation(value: list[str], entry: list[str]) -> str | None:
    """'is', 'covers' or 'inside': how an exclusion path relates to a never-exclude folder."""
    v_rx, e_rx = pattern(value, placeholders=False), pattern(entry)
    target = sample(entry)
    if e_rx.fullmatch("\\".join(value)) or v_rx.fullmatch("\\".join(target)):
        return "is"
    if any(v_rx.fullmatch("\\".join(target[:k])) for k in range(1, len(target))):
        return "covers"
    if len(entry) > 1 and any(e_rx.fullmatch("\\".join(value[:k])) for k in range(1, len(value))):
        return "inside"
    return None


def shown(entry: dict) -> str:
    """A list entry as the user should read it. Microsoft's Contoso example stands for any app."""
    if entry.get("any_app"):
        return f"an installed app's program folder, such as {entry['forms'][1]}"
    return " or ".join(entry["forms"])


# ---------------------------------------------------------------- checks


def check_folders(ex: Exclusion, path: str, platform: str, report: Report) -> None:
    windows = platform == "windows"
    value = normalise(path, windows)
    entries = RULES["never_folders"]["windows" if windows else "unix"]
    covered = []
    for entry in entries:
        found = None
        for form in entry["forms"]:
            found = relation(value, normalise(form, windows))
            if found:
                break
        if found == "is":
            report.add(
                "FAIL",
                "never-exclude lists",
                ex.where,
                f"a never-exclude folder: {shown(entry)}" + cite("never-folders"),
            )
            return
        if found == "covers":
            covered.append(shown(entry))
        elif found == "inside":
            report.add(
                "CHECK",
                "never-exclude lists",
                ex.where,
                f"inside a never-exclude folder ({shown(entry)}): "
                "confirm the narrower path is what the evidence needs" + cite("never-folders"),
            )
    if covered:
        report.add(
            "FAIL",
            "never-exclude lists",
            ex.where,
            f"covers {len(covered)} never-exclude folder(s): " + "; ".join(covered) + cite("never-folders"),
        )
    last = value[-1]
    m = re.fullmatch(r"\*(\.[\w.]+)", last)
    if m and m.group(1).lower() in {e.lower() for e in RULES["never_extensions"]}:
        report.add(
            "CHECK",
            "never-exclude lists",
            ex.where,
            f"excludes every {m.group(1)} file in that folder, "
            "an extension Microsoft lists as never to exclude" + cite("never-extensions"),
        )


def check_extension(ex: Exclusion, report: Report) -> None:
    ext = "." + ex.value.lower().lstrip(".")
    never = {e.lower() for e in RULES["never_extensions"]}
    if ext in {e.lower() for e in RULES["image_extensions"]}:
        report.add(
            "CHECK",
            "never-exclude lists",
            ex.where,
            "on the never-exclude list, allowed only with strict update policies" + cite("image-types"),
        )
    elif ext in never:
        report.add(
            "FAIL", "never-exclude lists", ex.where, "a never-exclude extension" + cite("never-extensions")
        )
    report.add(
        "CHECK",
        "form and scope",
        ex.where,
        "applies to every such file on the device: restrict it "
        "with a path such as <folder>\\*" + ext + cite("extension-anywhere"),
    )


def check_process(ex: Exclusion, platform: str | None, report: Report) -> None:
    name = SEP.split(ex.value.rstrip("\\/"))[-1]
    has_path = bool(SEP.search(ex.value))
    lists = []
    if platform in (None, "windows"):
        lists.append(("Windows", RULES["never_processes"]["windows"]))
    if platform in (None, "linux", "macos"):
        lists.append(("Linux and macOS", RULES["never_processes"]["unix"]))
    for label, entries in lists:
        for entry in entries:
            if name.lower() in (f.lower() for f in entry["forms"]):
                report.add(
                    "FAIL",
                    "never-exclude lists",
                    ex.where,
                    f"a never-exclude process on {label}: {shown(entry)}" + cite("never-processes"),
                )
    if not has_path:
        if platform in (None, "windows") and re.search(r"[*?]", name):
            report.add(
                "FAIL",
                "form and scope",
                ex.where,
                "a wildcard in an image name" + cite("image-name-wildcards"),
            )
        report.add(
            "CHECK", "form and scope", ex.where, "an image name: use the full path" + cite("image-name")
        )
    elif platform:
        check_folders(ex, ex.value, platform, report)


def check_path(ex: Exclusion, path: str, platform: str | None, report: Report) -> None:
    if not SEP.search(path) and not re.match(r"%[^%]+%", path):
        if platform in (None, "windows"):
            report.add("FAIL", "form and scope", ex.where, "a file name without a path" + cite("full-path"))
        else:
            report.add(
                "CHECK",
                "form and scope",
                ex.where,
                "a name-only exclusion matches that name anywhere" + cite("name-only-unix"),
            )
        return
    if platform:
        check_folders(ex, path, platform, report)


def check_wildcards(ex: Exclusion, path: str, platform: str | None, report: Report) -> None:
    if platform != "windows":
        return
    variables = re.findall(r"%[^%\\/]+%", path)
    count = len(re.findall(r"[*?]", re.sub(r"%[^%\\/]+%", "", path))) + len(variables)
    if count > RULES["max_wildcards"]:
        report.add("FAIL", "wildcards and variables", ex.where, f"{count} wildcards" + cite("max-wildcards"))
    if re.match(r"[*?]:", path):
        report.add(
            "FAIL",
            "wildcards and variables",
            ex.where,
            "a wildcard for the drive letter" + cite("drive-letter"),
        )
    for var in variables:
        known = VARIABLES.get(var.upper())
        if not known:
            report.add(
                "CHECK",
                "wildcards and variables",
                ex.where,
                f"{var} is not in Microsoft's table: confirm "
                "what it resolves to for LocalSystem" + cite("system-context"),
            )
        elif not known["same_as_user"]:
            report.add(
                "CHECK",
                "wildcards and variables",
                ex.where,
                f"{var} resolves to "
                f"{known['resolves_to']} for LocalSystem, not the user's folder" + cite("system-context"),
            )
        else:
            report.add("INFO", None, ex.where, f"{var} resolves to {known['resolves_to']}")


def check_contextual(ex: Exclusion, platform: str | None, report: Report) -> str:
    """Checks the restriction syntax; returns the path part."""
    group = "contextual syntax"
    m = re.match(r"(?s)(.*?)(\\?):\{(.*)\}$", ex.value)
    if not m:
        report.add("FAIL", group, ex.where, "cannot read the restrictions" + cite("contextual-backslash"))
        return ex.value
    path, backslash, body = m.groups()
    if not backslash:
        report.add("FAIL", group, ex.where, "no backslash before the colon" + cite("contextual-backslash"))
    if platform in ("linux", "macos"):
        report.add(
            "FAIL",
            group,
            ex.where,
            f"contextual exclusions do not exist on {platform}" + cite("contextual-windows-only"),
        )
    keywords = RULES["contextual_keywords"]
    seen: dict[str, set[str]] = {}
    for pair in re.findall(r"(?:[^,\"]|\"[^\"]*\")+", body):
        key, _, value = pair.strip().partition(":")
        value = value.strip()
        exact = key if key in keywords else None
        loose = next((k for k in keywords if k.lower() == key.lower()), None)
        if not exact:
            if loose:
                report.add(
                    "FAIL", group, ex.where, f"{key} must be written {loose}" + cite("contextual-case")
                )
            else:
                report.add(
                    "FAIL", group, ex.where, f"{key} is not a restriction keyword: use " + ", ".join(keywords)
                )
            key = loose or key
        if key in keywords and key != "Process":
            allowed = keywords[key]
            if value not in allowed:
                right = next((a for a in allowed if a.lower() == value.lower()), None)
                hint = f"must be written {right}" if right else f"is not one of {', '.join(allowed)}"
                report.add("FAIL", group, ex.where, f"{key}:{value} {hint}" + cite("contextual-case"))
            seen.setdefault(key, set()).add(value.lower())
    for key, values in seen.items():
        if len(values) > 1:
            report.add(
                "FAIL",
                group,
                ex.where,
                f"{key} given {len(values)} values: the pairs are ANDed, so the "
                "exclusion never applies" + cite("contextual-and"),
            )
    return path


def check_server(ex: Exclusion, path: str, report: Report) -> None:
    value = "\\".join(normalise(path, True))
    if ex.type == "extension":
        value = "*." + ex.value.lower().lstrip(".")
    for listed in RULES["server_exclusions"]:
        for item in listed["values"]:
            if "\\".join(normalise(item, True)) == value:
                what = "a built-in exclusion" if listed["built_in"] else "an automatic server role exclusion"
                report.add(
                    "CHECK",
                    "server roles",
                    ex.where,
                    f"already {what} on Windows Server "
                    f"({listed['source']}), for real-time protection only" + cite("server-rtp-only"),
                )
                return


def check_record(found: list[Exclusion], structured: bool, today: dt.date, report: Report) -> None:
    group = "record"
    if not structured:
        report.add(
            "CHECK",
            group,
            "record",
            "no owner, review date or justification for any exclusion: give them as CSV or JSON columns",
        )
        return
    for ex in found:
        if not ex.owner:
            report.add("CHECK", group, ex.where, "no owner")
        if not ex.justification:
            report.add("CHECK", group, ex.where, "no justification: name the observed problem it fixes")
        if not ex.review:
            report.add("CHECK", group, ex.where, "no review date")
        else:
            try:
                review = dt.date.fromisoformat(ex.review)
            except ValueError:
                report.add("CHECK", group, ex.where, f"review date {ex.review!r} is not YYYY-MM-DD")
            else:
                if review < today:
                    report.add("FAIL", group, ex.where, f"the review date {ex.review} has passed")
    workloads = sorted({ex.workload for ex in found if ex.workload})
    if len(workloads) > 1:
        report.add(
            "CHECK",
            group,
            "list",
            f"one list for {len(workloads)} workloads ({', '.join(workloads)})" + cite("one-list"),
        )
    seen: dict[tuple, int] = {}
    for ex in found:
        key = (ex.type, ex.value.lower())
        if key in seen:
            report.add("CHECK", group, ex.where, f"the same as exclusion {seen[key]}")
        seen.setdefault(key, ex.number)


def blast_radius(ex: Exclusion, report: Report) -> None:
    if ex.type == "process":
        report.add(
            "INFO",
            None,
            ex.where,
            f"blast radius: network protection and all {len(RULES['asr_rules'])} "
            "ASR rules stop inspecting or enforcing on this process, and files it opens are not scanned"
            + cite("process-blast"),
        )
    else:
        last = SEP.split(re.sub(r"\\?:\{.*$", "", ex.value).rstrip("\\/"))[-1]
        if ex.type == "extension":
            reach = "every file with that extension, anywhere"
        elif "." in last or "*" in last or "?" in last:
            reach = "the matching file or files"
        else:
            reach = "the folder and its subfolders"
        report.add(
            "INFO",
            None,
            ex.where,
            f"blast radius: {reach}; file and certificate indicators stop "
            "covering it, and so do the ASR rules listed as honouring antivirus exclusions" + cite("iocs"),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", help="the exclusions: CSV, JSON, Get-MpPreference output or TYPE VALUE lines")
    parser.add_argument(
        "--platform",
        choices=["windows", "linux", "macos"],
        help="the platform when the file does not give one (default: worked out per value)",
    )
    parser.add_argument(
        "--today",
        default=dt.date.today().isoformat(),
        help="the date review dates are compared with (YYYY-MM-DD)",
    )
    args = parser.parse_args(argv)
    report = Report()
    try:
        found, structured = read(Path(args.file), args.platform)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"FAIL file: cannot read it: {exc}")
        print("Passes: none")
        return 2
    if not found:
        print("FAIL file: no exclusions found")
        print("Passes: none")
        return 2
    report.add(
        "INFO",
        None,
        "rules",
        f"read {RULES['read']} from Microsoft Learn (Defender for Endpoint exclusion pages)",
    )
    for ex in found:
        platform = platform_of(ex)
        path = ex.value
        if ex.type == "contextual":
            path = check_contextual(ex, platform, report)
        if ex.type == "extension":
            check_extension(ex, report)
        elif ex.type == "process":
            check_process(ex, platform, report)
        else:
            check_path(ex, path, platform, report)
        if ex.type != "extension":
            check_wildcards(ex, path, platform, report)
        if platform in (None, "windows"):
            check_server(ex, path, report)
        blast_radius(ex, report)
    check_record(found, structured, dt.date.fromisoformat(args.today), report)
    honour = [r["name"] for r in RULES["asr_rules"] if r["honours_antivirus_file_folder_exclusions"]]
    report.add(
        "INFO",
        None,
        "ASR rules",
        "these honour antivirus file and folder exclusions, so a path or "
        "extension exclusion switches them off for what it covers: " + "; ".join(honour),
    )
    report.add(
        "INFO",
        None,
        "not assessed",
        "whether the evidence is real, which server roles are installed, "
        "and exclusions set elsewhere (per-rule ASR, indicators, other policies)",
    )
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
