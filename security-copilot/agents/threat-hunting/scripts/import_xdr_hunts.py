#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Compile hunts from an xdr-detections checkout into extra KQL skills for the threat-hunting agent.

Each hunt file (hunts/<area>/<name>.yaml: title, question, mitre, tables, query, triage, promote)
becomes a KQL skill named Hunt<Name>:

- the query goes to kql/imported/Hunt<Name>.kql, with each fixed lookback such as ago(7d) turned
  into an input (Window1, Window2, ...) whose default is the original value, and `| take 50`
  added when the query has no take, top or limit;
- the skill's description is the hunt's question, the tables it reads, and its triage notes;
- the hunt's test cases (tests/hunts/<area>/<name>.yaml) go to tests/Hunt<Name>.yaml, with the
  window inputs set to their defaults, so the agent's cases test the same rows;
- the skill and its child skill entry go between the "# BEGIN imported hunts" and
  "# END imported hunts" markers in agent.yaml.

The skills name physical Defender tables (Target: Defender), unlike the agent's own pack, which
reads logical datasets. Nothing is imported unless you run this. The import is pinned: --commit
must equal the checkout's HEAD and the checkout must be clean. Running it again replaces the
previous import.

  python scripts/import_xdr_hunts.py --source ../xdr-detections --commit 3a66569
  python scripts/import_xdr_hunts.py --source ../xdr-detections --commit 3a66569 --area endpoint --area email
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

AGENT_DIR = Path(__file__).resolve().parents[1]
BEGIN = "# BEGIN imported hunts"
END = "# END imported hunts"
HEADER = "# Imported from xdr-detections"
AGO_RE = re.compile(r"ago\((\d+[dhm])\)")
BOUNDED_RE = re.compile(r"\|\s*(take|top|limit)\b", re.IGNORECASE)
TAKE = 50


class ImportError_(Exception):
    pass


def git(source: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ImportError_(f"git {' '.join(args)} failed in {source}: {result.stderr.strip()}")
    return result.stdout.strip()


def pinned_commit(source: Path, commit: str) -> str:
    head = git(source, "rev-parse", "HEAD")
    wanted = git(source, "rev-parse", "--verify", f"{commit}^{{commit}}")
    if head != wanted:
        raise ImportError_(f"{source} is at {head[:12]}, not {commit}: check out the pinned commit first")
    if git(source, "status", "--porcelain", "--", "hunts", "tests/hunts"):
        raise ImportError_(
            f"{source} has local changes under hunts/ or tests/hunts/: import from a clean tree"
        )
    return head


def skill_name(stem: str) -> str:
    return "Hunt" + "".join(part[:1].upper() + part[1:] for part in re.split(r"[^A-Za-z0-9]+", stem) if part)


def windows(query: str) -> tuple[str, list[tuple[str, str]]]:
    """Turn each distinct fixed lookback into an input, in order of first appearance."""
    found: list[str] = []
    for value in AGO_RE.findall(query):
        if value not in found:
            found.append(value)
    names = [(f"Window{i}", value) for i, value in enumerate(found, start=1)]
    by_value = {value: name for name, value in names}
    return AGO_RE.sub(lambda m: "ago({{" + by_value[m.group(1)] + "}})", query), names


def bounded(query: str) -> str:
    body = query.rstrip()
    if BOUNDED_RE.search(body):
        return body + "\n"
    return f"{body}\n| take {TAKE}\n"


def one_line(text: str) -> str:
    return " ".join(str(text or "").split())


def block(text: str, indent: int) -> list[str]:
    pad = " " * indent
    return textwrap.wrap(
        text,
        100 - indent,
        initial_indent=pad,
        subsequent_indent=pad,
        break_long_words=False,
        break_on_hyphens=False,
    )


def compile_hunt(path: Path, source: Path, commit: str) -> dict:
    hunt = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("title", "question", "tables", "query", "triage"):
        if not hunt.get(key):
            raise ImportError_(f"{path}: no {key}")
    query = str(hunt["query"])
    if "{{" in query or "}}" in query:
        raise ImportError_(f"{path}: the query holds braces the renderer would read as a placeholder")
    query, inputs = windows(query)
    rel = path.relative_to(source).as_posix()
    techniques = sorted({t for m in hunt.get("mitre") or [] for t in m.get("techniques") or []})
    description = (
        f"{one_line(hunt['question'])} Reads {', '.join(hunt['tables'])}."
        + (f" ATT&CK {', '.join(techniques)}." if techniques else "")
        + f" How to read the rows: {one_line(hunt['triage'])}"
    )
    name = skill_name(path.stem)
    kql = f"// {hunt['title']}\n// {HEADER[2:]} {rel} at {commit[:12]}.\n" + bounded(query)
    test_path = source / "tests" / "hunts" / path.parent.name / path.name
    tests = None
    if test_path.is_file():
        tests = with_inputs(test_path.read_text(encoding="utf-8"), inputs, test_path)
    return {
        "name": name,
        "title": str(hunt["title"]),
        "description": description,
        "inputs": inputs,
        "kql": kql,
        "tests": tests,
        "source": rel,
    }


def with_inputs(text: str, inputs: list[tuple[str, str]], where: Path) -> str:
    """The hunt's cases as written (anchors and comments kept), each given the window defaults.

    Hunt cases take no inputs, so the defaults go in front of each case's `expect:` line."""
    if not inputs:
        return text
    if re.search(r"^\s+inputs:", text, re.M):
        raise ImportError_(f"{where}: a hunt case already has inputs; merge them by hand")
    line = "    inputs: {" + ", ".join(f'{n}: "{v}"' for n, v in inputs) + "}"
    out, count = re.subn(r"^    expect:", line + "\n    expect:", text, flags=re.M)
    if count == 0:
        raise ImportError_(f"{where}: no case has an expect line")
    return out


def skill_yaml(hunt: dict) -> list[str]:
    lines = [
        f"      - Name: {hunt['name']}",
        f"        DisplayName: {json_safe(hunt['title'])}",
        "        Description: >-",
        *block(hunt["description"], 10),
    ]
    if hunt["inputs"]:
        lines.append("        Inputs:")
        for name, value in hunt["inputs"]:
            lines += [
                f"          - Name: {name}",
                f"            Description: How far back window {name[-1]} reads, as a KQL timespan.",
                "            Required: false",
                f'            DefaultValue: "{value}"',
            ]
    lines += [
        "        Settings:",
        "          Target: Defender",
        f'          Template: "{{{{file:kql/imported/{hunt["name"]}.kql}}}}"',
        "",
    ]
    return lines


def json_safe(text: str) -> str:
    """A YAML scalar that stays a plain string whatever the title holds."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def replace_region(text: str, indent: str, new_lines: list[str], which: int) -> str:
    """Replace what sits between the which-th BEGIN and END marker pair."""
    lines = text.splitlines()
    begins = [i for i, line in enumerate(lines) if line.strip() == BEGIN]
    ends = [i for i, line in enumerate(lines) if line.strip() == END]
    if len(begins) != 2 or len(ends) != 2:
        raise ImportError_(f"agent.yaml needs two '{BEGIN}' and two '{END}' markers")
    start, stop = begins[which], ends[which]
    if not lines[start].startswith(indent):
        raise ImportError_(f"agent.yaml: marker {which + 1} is not indented as expected")
    return "\n".join(lines[: start + 1] + new_lines + lines[stop:]) + "\n"


def clear_previous(agent_dir: Path) -> list[str]:
    removed = []
    imported = agent_dir / "kql" / "imported"
    if imported.is_dir():
        for path in sorted(imported.glob("*.kql")):
            path.unlink()
            removed.append(path.name)
    for path in sorted((agent_dir / "tests").glob("Hunt*.yaml")):
        if path.read_text(encoding="utf-8").startswith(HEADER):
            path.unlink()
            removed.append(path.name)
    return removed


def run(source: Path, commit: str, areas: list[str], agent_dir: Path) -> list[dict]:
    pinned = pinned_commit(source, commit)
    paths = sorted((source / "hunts").glob("*/*.yaml"))
    if areas:
        paths = [p for p in paths if p.parent.name in areas]
    if not paths:
        raise ImportError_(f"no hunts found under {source / 'hunts'}")
    hunts = [compile_hunt(p, source, pinned) for p in paths]
    names = [h["name"] for h in hunts]
    clashes = sorted({n for n in names if names.count(n) > 1})
    if clashes:
        raise ImportError_(f"two hunts compile to the same skill name: {clashes}")

    clear_previous(agent_dir)
    manifest = agent_dir / "agent.yaml"
    text = manifest.read_text(encoding="utf-8")
    # Skills already in the pack (outside the markers) win over an imported hunt of the same name.
    begin, end = text.index(BEGIN), text.index(END)
    outside = set(re.findall(r"^      - Name: (\w+)", text[:begin] + text[end:], re.M))
    hunts = [h for h in hunts if h["name"] not in outside]

    (agent_dir / "kql" / "imported").mkdir(parents=True, exist_ok=True)
    for hunt in hunts:
        (agent_dir / "kql" / "imported" / f"{hunt['name']}.kql").write_text(hunt["kql"], encoding="utf-8")
        if hunt["tests"] is not None:
            note = f"{HEADER} tests/hunts/{hunt['source'].split('/', 1)[1]} at {pinned[:12]}.\n"
            (agent_dir / "tests" / f"{hunt['name']}.yaml").write_text(note + hunt["tests"], encoding="utf-8")

    skills = [f"      # xdr-detections at {pinned[:12]}, {len(hunts)} hunts"]
    for hunt in hunts:
        skills += skill_yaml(hunt)
    children = [f"          - {h['name']}" for h in hunts]
    text = replace_region(text, "      ", skills, 0)
    text = replace_region(text, "          ", children, 1)
    manifest.write_text(text, encoding="utf-8")
    return hunts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", required=True, type=Path, help="an xdr-detections checkout")
    parser.add_argument("--commit", required=True, help="the commit to import; must be the checkout's HEAD")
    parser.add_argument("--area", action="append", default=[], help="only these hunt folders (repeatable)")
    parser.add_argument("--agent-dir", type=Path, default=AGENT_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        hunts = run(args.source.resolve(), args.commit, args.area, args.agent_dir.resolve())
    except ImportError_ as exc:
        print(f"import_xdr_hunts: {exc}", file=sys.stderr)
        return 1
    for hunt in hunts:
        windows_note = ", ".join(f"{n}={v}" for n, v in hunt["inputs"]) or "no windows"
        tests_note = "tests" if hunt["tests"] is not None else "NO TESTS"
        print(f"{hunt['name']}: {hunt['source']} ({windows_note}; {tests_note})")
    print(f"{len(hunts)} hunts imported. Run the agent's cases before committing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
