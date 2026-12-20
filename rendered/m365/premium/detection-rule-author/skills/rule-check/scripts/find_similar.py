"""Find existing rules that already cover what a new rule detects.

Usage: python find_similar.py NEW_RULE EXISTING [EXISTING ...] [--top N] [--threshold 0.4]

NEW_RULE is a rule file in any layout check_rule.py reads, or a .kql or .txt query. Each EXISTING is
a rule file, a query file, or a folder of them (searched recursively for .yaml, .yml, .json, .kql
and .txt files). Rules are compared on what they read and what they look for: the tables, the
ActionType and other string values they filter on, the columns they filter on, and the ATT&CK
techniques they name. The score runs from 0 (nothing shared) to 1 (the same).

Prints CHECK lines for close matches and for existing files it cannot read, INFO lines for the rest
of the top matches, then "Passes:". Exit code 0 (a close match is a question, not a failure), 2 when
the new rule cannot be read. Files over 5 MB or nested deeper than 64 levels are not read.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_rule import MAX_DEPTH, one_line, read_text, strip, tables_in, too_deep  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

SUFFIXES = {".yaml", ".yml", ".json", ".kql", ".txt"}
WEIGHTS = {"tables": 0.2, "values": 0.5, "columns": 0.15, "techniques": 0.15}


def read_rule(path: Path) -> dict | None:
    """The query, name and techniques of one rule file, or None when it holds no query."""
    text = read_text(str(path))
    if path.suffix in (".kql", ".txt"):
        return {"name": path.stem, "query": text, "techniques": set()}
    data = json.loads(text) if path.suffix == ".json" else load(text)
    if too_deep(data):
        raise ValueError(f"nested deeper than {MAX_DEPTH} levels")
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("resources"), list):
        for resource in data["resources"]:
            if isinstance(resource, dict) and isinstance(resource.get("properties"), dict):
                data = resource["properties"]
                break
    elif isinstance(data.get("properties"), dict):
        data = data["properties"]
    query = data.get("query")
    if not isinstance(query, str) or not query.strip():
        return None
    name = next((v for v in (data.get(k) for k in ("display_name", "displayName", "name", "title"))
                 if isinstance(v, str) and v), path.stem)
    return {"name": name, "query": query, "techniques": set(re.findall(r"\bT\d{4}(?:\.\d{3})?\b", text))}


def features(rule: dict) -> dict[str, set[str]]:
    query = rule["query"]
    values = {v.lower() for pair in re.findall(r"\"([^\"\n]{3,})\"|'([^'\n]{3,})'", query) for v in pair if v}
    plain = strip(query)
    operators = r"(?:==|=~|!=|!~|has|contains|startswith|endswith|in\b|in~|matches)"
    columns = set(re.findall(r"\b([A-Z][A-Za-z0-9_]+)\s*" + operators, plain))
    return {
        "tables": set(tables_in(query)),
        "values": values,
        "columns": columns,
        "techniques": {t.split(".")[0] for t in rule["techniques"]},
    }


def score(a: dict[str, set[str]], b: dict[str, set[str]]) -> float:
    total, weight = 0.0, 0.0
    for key, w in WEIGHTS.items():
        if not a[key] and not b[key]:
            continue
        total += w * len(a[key] & b[key]) / len(a[key] | b[key])
        weight += w
    return total / weight if weight else 0.0


def candidates(paths: list[str]) -> tuple[list[Path], list[str]]:
    """The rule files under each path, and the paths that are neither a file nor a folder."""
    found, missing = [], []
    for item in paths:
        path = Path(item)
        if path.is_dir():
            found += sorted(p for p in path.rglob("*") if p.suffix in SUFFIXES and p.is_file())
        elif path.is_file():
            found.append(path)
        else:
            missing.append(item)
    return found, missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rule", help="the new rule or query")
    parser.add_argument("existing", nargs="+", help="existing rule files or folders")
    parser.add_argument("--top", type=int, default=5, help="how many matches to list (default 5)")
    parser.add_argument("--threshold", type=float, default=0.4,
                        help="score from which a match is a CHECK (default 0.4)")
    args = parser.parse_args(argv)
    try:
        new = read_rule(Path(args.rule))
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(one_line(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    if new is None:
        print("FAIL file: no query found in the new rule")
        print("Passes: none")
        return 2
    mine = features(new)
    lines: list[str] = []
    scored, skipped, unreadable = [], 0, []
    files, missing = candidates(args.existing)
    for item in missing:
        unreadable.append(f"CHECK {item!r}: not a file or a folder, so nothing in it was compared")
    for path in files:
        if path.resolve() == Path(args.rule).resolve():
            continue
        try:
            other = read_rule(path)
        except (OSError, ValueError, YamlError, RecursionError) as exc:
            unreadable.append(f"CHECK {str(path)!r}: cannot read it ({exc}), so it was not compared")
            continue
        if other is None:
            skipped += 1
            continue
        theirs = features(other)
        shared = sorted((mine["tables"] & theirs["tables"]) | (mine["values"] & theirs["values"]))
        scored.append((score(mine, theirs), other["name"], str(path), shared))
    scored.sort(key=lambda item: -item[0])
    close = [s for s in scored if s[0] >= args.threshold]
    for value, name, path, shared in close[: args.top]:
        lines.append(f"CHECK {path}: {name!r} scores {value:.2f} and shares "
                     f"{', '.join(map(repr, shared[:6])) or 'its shape'}: read it before adding a rule that "
                     "may duplicate it")
    lines += unreadable
    for value, name, path, _ in [s for s in scored if s[0] < args.threshold][: max(0, args.top - len(close))]:
        lines.append(f"INFO {path}: {name!r} scores {value:.2f}")
    lines.append(f"INFO compared: {len(scored)} rule(s) with a query, {skipped} file(s) without one, "
                 f"{len(unreadable)} not read")
    for line in lines:
        print(one_line(line))
    print("Passes: " + ("no close match" if not close and not unreadable else "none"))
    return 0

if __name__ == "__main__":
    sys.exit(main())
