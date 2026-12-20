"""Tests for the mde-exclusion-check skill: the check over its examples and the input forms."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_exclusions.py"
REFS = SKILL / "references"
RULES = json.loads((REFS / "exclusion-rules.json").read_text(encoding="utf-8"))
ALL_GROUPS = (
    "Passes: never-exclude lists, form and scope, wildcards and variables, contextual syntax, "
    "server roles, record"
)


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--today", "2026-12-20"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, done.stdout


def write(tmp_path: Path, name: str, text: str) -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_good_exclusions_pass():
    code, out = run(str(REFS / "good-exclusions.csv"))
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert "blast radius: the matching file or files" in out
    assert out.splitlines()[-1] == ALL_GROUPS


def test_bad_exclusions_fail_for_each_mistake():
    code, out = run(str(REFS / "bad-exclusions.csv"))
    assert code == 1
    for line in [
        "FAIL 1 process powershell.exe: a never-exclude process on Windows: powershell.exe",
        "FAIL 2 path C:\\Windows\\Temp\\: a never-exclude folder: %Windir%\\Temp",
        "FAIL 3 extension .ps1: a never-exclude extension",
        "FAIL 6 path agent.exe: a file name without a path",
        "FAIL 7 path C:\\Program Files: covers 2 never-exclude folder(s)",
        "FAIL 8 path *:\\data: a wildcard for the drive letter",
        "FAIL 9 path C:\\*\\*\\*\\*\\*\\*\\*\\logs: 7 wildcards",
        "FAIL 10 contextual C:\\data\\cache:{PathType:file}: no backslash before the colon",
        "pathtype must be written PathType",
        "ScanTrigger given 2 values: the pairs are ANDed, so the exclusion never applies",
        "FAIL 12 process /usr/bin/python3: a never-exclude process on Linux and macOS",
        "FAIL 13 path /: a never-exclude folder: /",
        "contextual exclusions do not exist on linux",
        "FAIL 2 path C:\\Windows\\Temp\\: the review date 2026-01-31 has passed",
        "CHECK 1 process powershell.exe: an image name: use the full path",
        "CHECK 4 extension .png: on the never-exclude list, allowed only with strict update policies",
        "CHECK 5 path %TEMP%\\build: %TEMP% resolves to C:\\Windows\\TEMP for LocalSystem",
        "CHECK 5 path %TEMP%\\build: inside a never-exclude folder (%Windir%\\Temp",
        "(Print Server exclusions), for real-time protection only",
        "(Web Server exclusions), for real-time protection only",
        "CHECK 1 process powershell.exe: no owner",
        "CHECK 3 extension .ps1: no justification",
        "CHECK list: one list for 4 workloads (build, etl, print, web)",
        "INFO 1 process powershell.exe: blast radius: network protection and all",
    ]:
        assert line in out, line
    assert out.splitlines()[-1] == "Passes: none"


def test_every_cited_rule_is_on_record():
    _, out = run(str(REFS / "bad-exclusions.csv"))
    cited = re.findall(r"\[Learn, ([^:\]]+): ([^\]]+)\]", out)
    assert cited
    held = {(RULES["sources"][r["source"]]["short"], r["section"]) for r in RULES["rules"].values()}
    for page, section in cited:
        assert (page, section) in held, (page, section)
    script = (SKILL / "scripts" / "check_exclusions.py").read_text(encoding="utf-8")
    for rule in re.findall(r'cite\("([^"]+)"\)', script):
        assert rule in RULES["rules"], rule


def test_no_page_text_is_kept():
    # The licence of the pages' text is not confirmed: facts, our own rule statements, page
    # titles and section headings only.
    assert "quotes" not in RULES
    for rule in RULES["rules"].values():
        assert set(rule) == {"rule", "source", "section"}
    for kind in ("never_folders", "never_processes"):
        for entries in RULES[kind].values():
            for entry in entries:
                assert set(entry) <= {"forms", "any_app"}, entry


def test_get_mppreference_output(tmp_path):
    text = (
        "ExclusionExtension : {.log}\n"
        "ExclusionPath      : {C:\\Users\\*, D:\\Builds\\Cache}\n"
        "ExclusionProcess   : {msbuild.exe, C:\\Tools\\agent.exe}\n"
    )
    code, out = run(write(tmp_path, "mp.txt", text))
    assert code == 1
    assert "FAIL 2 path C:\\Users\\*: a never-exclude folder" in out
    assert "FAIL 4 process msbuild.exe: a never-exclude process on Windows" in out
    assert "CHECK record: no owner, review date or justification" in out
    assert "5 process C:\\Tools\\agent.exe" in out


def test_plain_lines_json_and_paths_inside(tmp_path):
    code, out = run(
        write(tmp_path, "plain.txt", "# a comment\nfolder C:\\Users\\bob\\AppData\\Local\\Temp\\x\n")
    )
    assert "inside a never-exclude folder (C:\\Users\\ or C:\\Users\\*)" in out
    rows = [
        {
            "type": "folder",
            "value": "/usr/lib/app",
            "platform": "linux",
            "owner": "a",
            "review_date": "2027-01-01",
            "justification": "b",
        },
        {
            "type": "process",
            "value": "%ProgramFiles%\\Java\\bin\\java.exe",
            "owner": "a",
            "review_date": "2027-01-01",
            "justification": "b",
        },
    ]
    code, out = run(write(tmp_path, "list.json", json.dumps(rows)))
    assert "CHECK 1 path /usr/lib/app: inside a never-exclude folder (/usr/lib)" in out
    assert (
        "FAIL 2 process %ProgramFiles%\\Java\\bin\\java.exe: a never-exclude process on Windows: java.exe"
        in out
    )
    assert "inside a never-exclude folder (%ProgramFiles%\\Java or C:\\Program Files\\Java)" in out


def test_example_names_are_placeholders_only_in_microsoft_entries(tmp_path):
    # Contoso stands for any app in Microsoft's list, never in the exclusion under review.
    lines = [
        "type,value,platform",
        "path,%ProgramFiles%\\Contoso\\,windows",
        "path,C:\\Program Files\\Java,windows",
    ]
    code, out = run(write(tmp_path, "pf.csv", "\n".join(lines) + "\n"))
    assert code == 1
    assert (
        "FAIL 1 path %ProgramFiles%\\Contoso\\: a never-exclude folder: an installed app's program folder"
        in out
    )
    assert "FAIL 2 path C:\\Program Files\\Java: a never-exclude folder: %ProgramFiles%\\Java" in out


def test_unreadable_and_empty(tmp_path):
    code, out = run(str(tmp_path / "missing.csv"))
    assert code == 2
    code, out = run(write(tmp_path, "empty.txt", "# nothing\n"))
    assert code == 2 and "no exclusions found" in out


def test_references_record_their_sources():
    for key, source in RULES["sources"].items():
        assert source["url"].startswith("https://learn.microsoft.com/"), key
        assert "only facts" in source["licence"], key
        assert source["title"] and source["short"], key
        assert len(source["sha256"]) == 64, key
    assert len(RULES["never_extensions"]) >= 30
    assert RULES["max_wildcards"] == 6
    assert set(RULES["contextual_keywords"]) == {"PathType", "ScanType", "ScanTrigger", "Process"}
