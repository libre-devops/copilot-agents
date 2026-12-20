"""Check the tables and columns a KQL query or a test case file uses, against Microsoft's schemas.

A hunt or rule written against a column that does not exist returns nothing, which looks the same
as a clean result. This catches that before anyone runs the query: unknown tables, misspelt and
renamed tables and columns, `TimeGenerated` on a Defender table, and, for test case files, columns
and values that do not fit the table. It reads the query with patterns, not a KQL parser, so it
can miss a mistake; a name it cannot place is a CHECK, never a silent pass.

Usage:
    python scripts/check_columns.py FILE --target defender|sentinel [--tables EXTRA.json]

FILE is a .kql query, a rule or hunt file (YAML or JSON with a `query` key, or Sentinel ARM JSON
with `properties.query`), or a test case file (a `cases` list). Prints FAIL, CHECK and INFO
lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL, 2 when a file cannot be read.

Every input is treated as hostile: files over 5 MB, nesting deeper than 64 levels and text that
does not decode are refused with a FAIL, and control characters in printed values are escaped.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inputs  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

REFS = HERE.parent / "references"
TYPE_NAMES = {
    "string", "int", "long", "real", "double", "decimal", "bool", "boolean", "datetime", "date",
    "timespan", "time", "dynamic", "guid", "uniqueid",
}
# The schema pages spell a few types their own way; these are checked as the type on the right.
TYPE_ALIASES = {"boolean": "bool", "integer": "int", "enum": "string", "object": "dynamic",
                "double": "real", "decimal": "real"}
LITERAL_WORDS = {"True", "False", "TRUE", "FALSE", "NULL"}
IDENT = re.compile(r"(?<![\w$@])[A-Za-z_][A-Za-z0-9_]*")
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
TIMESPAN = re.compile(r"-?(?:\d+\.)?\d{1,2}:\d{2}:\d{2}(?:\.\d{1,7})?$")
OFFSET = re.compile(r"-(\d+|(\d+[dhms])+)$", re.IGNORECASE)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\S+$")
DYNAMIC_SHAPERS = ("evaluate", "bag_unpack", "pivot", "invoke", "parse_json(", "todynamic(")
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


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        line = one_line(f"{level} {where}: {message}")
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
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


# Schemas --------------------------------------------------------------------------------------


class Schema:
    def __init__(self, target: str, extra: Path | None):
        data = json.loads((REFS / f"tables-{target}.json").read_text(encoding="utf-8"))
        self.target = target
        self.read = data.get("read", "unknown")
        self.tables: dict[str, dict[str, str]] = {
            name: dict(t["columns"]) for name, t in data["tables"].items()
        }
        other = "sentinel" if target == "defender" else "defender"
        other_data = json.loads((REFS / f"tables-{other}.json").read_text(encoding="utf-8"))
        self.other_tables = set(other_data["tables"])
        self.other = {name: set(t["columns"]) for name, t in other_data["tables"].items()}
        self.custom: set[str] = set()
        if extra:
            given = json.loads(read_text(str(extra)))
            added = given.get("tables") if isinstance(given, dict) else None
            if not isinstance(added, dict):
                raise ValueError('--tables must hold {"tables": {"Name": {"Column": "type"}}}')
            for name, cols in added.items():
                cols = cols.get("columns", cols) if isinstance(cols, dict) else None
                if not isinstance(cols, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) for k, v in cols.items()
                ):
                    raise ValueError(f"--tables: {name!r} must map each column name to its type")
                self.tables[name] = dict(cols)
                self.custom.add(name)
        renames = json.loads((REFS / "renames.json").read_text(encoding="utf-8"))["renames"]
        self.renamed_tables = {r["old"]: r for r in renames if r["kind"] == "table"}
        self.renamed_columns = {(r["table"], r["old"]): r for r in renames if r["kind"] == "column"}
        self.renamed_values = {r["old"]: r for r in renames if r["kind"] == "value"}

    def other_columns(self, table: str) -> set[str]:
        """The table's columns in the other product's reference, if it has the table."""
        return self.other.get(table, set())

    def type_of(self, table: str, column: str) -> str:
        raw = self.tables[table][column]
        return TYPE_ALIASES.get(raw, raw)

    def close_tables(self, name: str) -> list[str]:
        lower = {t.lower(): t for t in self.tables}
        if name.lower() in lower:
            return [lower[name.lower()]]
        return difflib.get_close_matches(name, list(self.tables), n=2, cutoff=0.85)


# Reading files --------------------------------------------------------------------------------


def read_input(path: str) -> tuple[object, str | None]:
    """The file's data, and a note when it was read as a query only because it did not parse."""
    text = read_text(path)
    if path.endswith((".kql", ".csl", ".txt")):
        return text, None
    stripped = text.lstrip()
    if path.endswith(".json") or stripped.startswith(("{", "[")):
        data = json.loads(text)
    elif path.endswith((".yaml", ".yml")):
        data = load(text)
    else:
        try:
            data = load(text)
        except YamlError as exc:
            return text, f"not read as YAML ({exc}), so the whole file was checked as one query"
        if not isinstance(data, (dict, list)):
            return text, None
    if too_deep(data):
        raise ValueError(f"nested deeper than {MAX_DEPTH} levels")
    return data, None


def queries_in(data) -> list[tuple[str, str]]:
    """Every query in a rule or hunt file, or in a Sentinel ARM template."""
    found: list[tuple[str, str]] = []

    def walk(node, where: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "query" and isinstance(value, str):
                    found.append((where or "query", value))
                elif key == "Template" and isinstance(value, str) and "Target" in node:
                    found.append((f"{where} Template".strip(), value))
                else:
                    walk(value, f"{where}.{key}" if where else str(key))
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{where}[{i}]")

    walk(data, "")
    return found


# Query analysis -------------------------------------------------------------------------------


def strip_query(query: str) -> tuple[str, list[str]]:
    """The query with comments and string literals blanked, and the literals' values."""
    out: list[str] = []
    literals: list[str] = []
    i = 0
    n = len(query)
    while i < n:
        c = query[i]
        if query.startswith("//", i):
            end = query.find("\n", i)
            i = n if end == -1 else end
            continue
        if query.startswith("```", i):
            end = query.find("```", i + 3)
            end = n if end == -1 else end + 3
            literals.append(query[i + 3 : end - 3])
            out.append('""')
            i = end
            continue
        verbatim = c in "@hH" and i + 1 < n and query[i + 1] in "\"'" and (
            i == 0 or not (query[i - 1].isalnum() or query[i - 1] == "_")
        )
        if verbatim or c in "\"'":
            if verbatim:
                i += 1
            quote = query[i]
            j = i + 1
            buf = []
            while j < n and query[j] != quote:
                if query[j] == "\\" and not verbatim and j + 1 < n:
                    buf.append(query[j + 1])
                    j += 2
                    continue
                buf.append(query[j])
                j += 1
            literals.append("".join(buf))
            out.append('""')
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out), literals


def defined_names(text: str) -> set[str]:
    """Names the query itself creates: let, assignments, Name:type, as, parse ... with."""
    names: set[str] = set()
    names.update(re.findall(r"\blet\s+([A-Za-z_]\w*)", text))
    # (?<!\w) anchors each name at its start, so a long identifier is scanned once, not once per letter.
    names.update(re.findall(r"(?<!\w)([A-Za-z_]\w*)\s*=(?![=~>])", text))
    names.update(re.findall(r"(?<!\w)([A-Za-z_]\w*)\s*:\s*(?:" + "|".join(sorted(TYPE_NAMES)) + r")\b", text))
    names.update(re.findall(r"\bas\s+(?:hint\.\w+\s*=\s*\w+\s+)?([A-Za-z_]\w*)", text))
    for segment in re.findall(r"\bparse(?:-where|-kv)?\b[^|]{0,500}?\bwith\b([^|]*)", text):
        names.update(IDENT.findall(segment))
    for segment in re.findall(r"\bmv-(?:expand|apply)\b([^|]*)", text):
        names.update(re.findall(r"(?<!\w)([A-Za-z_]\w*)\s*=", segment))
    return names


def table_positions(text: str) -> list[str]:
    """Identifiers where a table or tabular expression is expected."""
    found: list[str] = []
    for statement in re.split(r";", text):
        body = re.sub(r"^\s*let\s+[A-Za-z_]\w*\s*=\s*(?:materialize\s*\(\s*|view\s*\(\s*\)\s*\{\s*)?",
                      "", statement.strip())
        first = re.match(r"\(?\s*([A-Za-z_]\w*)\s*(\()?", body)
        if first and not first.group(2) and first.group(1) not in ("let", "set", "declare", "print", "datatable",
                                             "range", "union", "search", "externaldata",
                                             "evaluate", "find", "materialize", "view", "toscalar"):
            found.append(first.group(1))
    for match in re.finditer(r"\b(?:join|lookup)\b[^(|]{0,300}\(\s*([A-Za-z_]\w*)", text):
        found.append(match.group(1))
    for match in re.finditer(r"\bunion\b((?:\s+\w+\s*=\s*\w+)*)\s+([^|;)]*)", text):
        for name in re.findall(r"[A-Za-z_]\w*\*?", match.group(2)):
            found.append(name)
    for match in re.finditer(r"(?:\bmaterialize|\btoscalar)\s*\(\s*([A-Za-z_]\w*)", text):
        found.append(match.group(1))
    return found


def column_candidates(text: str) -> list[str]:
    out: list[str] = []
    n = len(text)
    for match in IDENT.finditer(text):
        name = match.group(0)
        start, end = match.start(), match.end()
        # The nearest characters either side that are not white space, found without copying text.
        i = start - 1
        while i >= 0 and text[i].isspace():
            i -= 1
        j = end
        while j < n and text[j].isspace():
            j += 1
        if (i >= 0 and text[i] == ".") or (j < n and text[j] == "("):
            continue
        out.append(name)
    return out


def check_query(where: str, query: str, schema: Schema, report: Report) -> None:
    text, literals = strip_query(query)
    lets = set(re.findall(r"\blet\s+([A-Za-z_]\w*)", text))
    defined = defined_names(text)

    referenced: list[str] = []
    uncertain = False
    before = report.count()
    for name in dict.fromkeys(table_positions(text)):
        if name in lets or name.lower() in ("union", "kind", "withsource", "isfuzzy"):
            continue
        if name.endswith("*"):
            report.add("CHECK", where, f"`union {name}` reads tables by wildcard: their columns "
                       "are not checked")
            uncertain = True
            continue
        if name in schema.renamed_tables:
            entry = schema.renamed_tables[name]
            report.add("FAIL", where, f"{name} is renamed or removed: use "
                       f"{' or '.join(entry['new'])} (advanced hunting schema changes, "
                       f"{entry['source']})")
            if name in schema.tables:
                referenced.append(name)
            else:
                uncertain = True
            continue
        if name in schema.tables:
            referenced.append(name)
            continue
        close = schema.close_tables(name)
        if close:
            report.add("FAIL", where, f"{name} is not a {schema.target} table: did you mean "
                       f"{' or '.join(close)}?")
        elif name.endswith("_CL"):
            report.add("CHECK", where, f"{name} is a custom table: its columns are not checked; "
                       "pass its schema with --tables to check them")
        elif name in schema.other_tables:
            report.add("CHECK", where, f"{name} is in the other product's reference but not in "
                       f"the {schema.target} one: check the target, or whether the table is "
                       "streamed to this workspace")
        elif name[:1].isupper():
            report.add("CHECK", where, f"{name} is not a {schema.target} table in the reference "
                       "(a function, a watchlist or a table this reference lacks?): its columns "
                       "are not checked")
        else:
            report.add("CHECK", where, f"{name} reads like a function or parser, not a table: "
                       "its columns are not checked")
        uncertain = True
    report.passed("tables known", before)

    if referenced:
        report.add("INFO", where, f"reads {', '.join(dict.fromkeys(referenced))} "
                   f"({schema.target} reference read {schema.read})")
    if not referenced and not uncertain:
        report.add("CHECK", where, "no table found in the query: nothing to check columns against")
        return

    shaped = any(word in text for word in DYNAMIC_SHAPERS)
    known = {col for t in referenced for col in schema.tables[t]}
    lower_known = {col.lower(): col for col in known}
    before = report.count()
    seen: set[str] = set()
    for name in column_candidates(text):
        if name in seen or name in known or name in defined or name in lets:
            continue
        if name in schema.tables or name in schema.renamed_tables or name in LITERAL_WORDS:
            continue
        if name in TYPE_NAMES or not (name[:1].isupper() or name.lower() in lower_known):
            continue
        seen.add(name)
        renamed = [schema.renamed_columns[(t, name)] for t in referenced
                   if (t, name) in schema.renamed_columns]
        if renamed:
            entry = renamed[0]
            report.add("FAIL", where, f"{entry['table']}.{name} was replaced by "
                       f"{' or '.join(entry['new'])} (advanced hunting schema changes)")
        elif name.lower() in lower_known and any(
            name in schema.other_columns(t) for t in referenced
        ):
            report.add("CHECK", where, f"{name} is spelt {lower_known[name.lower()]} in the "
                       f"{schema.target} reference and {name} in the other one: only the tenant "
                       "can say which it has (run TABLE | getschema)")
        elif name.lower() in lower_known:
            report.add("FAIL", where, f"{name} is spelt {lower_known[name.lower()]} in the table: "
                       "KQL column names are case sensitive")
        elif name == "Timestamp" and schema.target == "sentinel" and any(
            t in schema.other_tables for t in referenced
        ):
            report.add("CHECK", where, "Timestamp is not in the Azure Monitor reference for "
                       f"{', '.join(t for t in referenced if t in schema.other_tables)}, which "
                       "lists TimeGenerated: check the column in the workspace before relying on it")
        elif name == "TimeGenerated" and schema.target == "defender":
            report.add("FAIL", where, "TimeGenerated is not a column of Defender advanced hunting "
                       "tables: use Timestamp (TimeGenerated is the Sentinel workspace column)")
        elif uncertain or shaped:
            tables = ", ".join(referenced) or "the tables found"
            report.add("CHECK", where, f"{name} is not a column of {tables}; the query reads other sources "
                       "or reshapes rows, so confirm it")
        else:
            close = difflib.get_close_matches(name, sorted(known), n=2, cutoff=0.8)
            hint = f": did you mean {' or '.join(close)}?" if close else ""
            report.add("FAIL", where, f"{name} is not a column of {', '.join(referenced)} in the "
                       f"{schema.target} reference{hint}")
    report.passed("columns known", before)

    before = report.count()
    for value in literals:
        if value in schema.renamed_values:
            entry = schema.renamed_values[value]
            report.add("FAIL", where, f"\"{value}\" is an old {entry['column']} value in "
                       f"{entry['table']}: Defender now writes \"{entry['new'][0]}\"")
    report.passed("no renamed values", before)


# Test case files ------------------------------------------------------------------------------


def value_error(kind: str, value) -> str | None:
    if value is None:
        return None
    if kind == "string":
        if isinstance(value, (dict, list)):
            return "write JSON held in a text column as text, in quotes"
        return None if isinstance(value, str) else "put the value in quotes"
    if kind in ("int", "long"):
        ok = isinstance(value, int) and not isinstance(value, bool)
        return None if ok else f"{value!r} is not a whole number"
    if kind == "real":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        return None if ok else f"{value!r} is not a number"
    if kind == "bool":
        return None if isinstance(value, bool) else f"{value!r} is not true or false"
    if kind == "datetime":
        text = value.strip() if isinstance(value, str) else ""
        if text == "now" or OFFSET.match(text) or ISO.match(text):
            return None
        return (f"{value!r} is not a time: write now, an offset back from now such as -10m, -2h "
                "or -1h30m, or a time with its zone such as 2026-12-01T10:00:00Z")
    if kind == "guid":
        return None if isinstance(value, str) and GUID.match(value) else f"{value!r} is not a GUID"
    if kind == "timespan":
        ok = isinstance(value, str) and TIMESPAN.match(value)
        return None if ok else f"{value!r} is not a timespan: write hh:mm:ss or d.hh:mm:ss"
    return None


def check_cases(cases: list, schema: Schema, report: Report) -> None:
    before_tables = report.count()
    tables_clean = True
    before = report.count()
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            report.add("FAIL", f"case {index}", "a case must be a mapping, so its rows were not checked")
            continue
        where = f"case {index} ({case.get('name', '?')!r})"
        rows = case.get("rows") or {}
        if not isinstance(rows, dict):
            report.add("FAIL", where, "`rows` must map each table name to a list of rows")
            continue
        for table, table_rows in rows.items():
            if not isinstance(table, str):
                report.add("FAIL", where, f"{table!r} is not a table name")
                continue
            if table in schema.renamed_tables:
                tables_clean = False
                new = " or ".join(schema.renamed_tables[table]["new"])
                report.add("FAIL", where, f"{table} is renamed or removed: use {new}")
                if table not in schema.tables:
                    continue
            if table not in schema.tables:
                tables_clean = False
                if schema.close_tables(table):
                    report.add("FAIL", where, f"{table} is not a {schema.target} table: did you "
                               f"mean {' or '.join(schema.close_tables(table))}?")
                else:
                    report.add("CHECK", where, f"{table} is not in the {schema.target} reference: "
                               "its columns are not checked; pass its schema with --tables")
                continue
            columns = schema.tables[table]
            if table_rows is not None and not isinstance(table_rows, list):
                report.add("FAIL", where, f"{table} must be a list of rows")
                continue
            for number, row in enumerate(table_rows or [], 1):
                if not isinstance(row, dict):
                    report.add("FAIL", where, f"{table} row {number} must be a mapping of column to value")
                    continue
                for column, value in row.items():
                    if column not in columns:
                        lower = {c.lower(): c for c in columns}
                        if str(column).lower() in lower:
                            hint = f": it is spelt {lower[str(column).lower()]}"
                        else:
                            close = difflib.get_close_matches(str(column), list(columns), n=1)
                            hint = f": did you mean {close[0]}?" if close else ""
                        report.add("FAIL", where, f"{table} row {number}: {table} has no column "
                                   f"{column!r}{hint}")
                        continue
                    problem = value_error(schema.type_of(table, column), value)
                    if problem:
                        report.add("FAIL", where, f"{table} row {number}: {column} "
                                   f"({schema.tables[table][column]}): {problem}")
    if tables_clean:
        report.passed("tables known", before_tables)
    report.passed("row columns and values match the tables", before)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", help="a .kql query, a rule or hunt file, or a test case file")
    parser.add_argument("--target", required=True, choices=["defender", "sentinel"],
                        help="Defender XDR advanced hunting, or a Sentinel (Log Analytics) workspace")
    parser.add_argument("--tables", type=Path,
                        help='extra tables as JSON: {"tables": {"Name": {"Column": "type"}}}')
    args = parser.parse_args(argv)
    report = Report()
    try:
        schema = Schema(args.target, args.tables)
        data, note = read_input(args.file)
    except (OSError, ValueError, KeyError, YamlError, RecursionError) as exc:
        print(one_line(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    if note:
        report.add("CHECK", "file", note)

    if isinstance(data, str):
        check_query("query", data, schema, report)
    elif isinstance(data, dict) and isinstance(data.get("cases"), list):
        report.add("INFO", "cases", f"{len(data['cases'])} case(s) checked against the "
                   f"{args.target} reference read {schema.read}")
        check_cases(data["cases"], schema, report)
    else:
        found = queries_in(data)
        if not found:
            print("FAIL file: no query found: give a .kql file, a file with a `query` key, or a "
                  "test case file")
            print("Passes: none")
            return 2
        for where, query in found:
            check_query(where, query, schema, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
