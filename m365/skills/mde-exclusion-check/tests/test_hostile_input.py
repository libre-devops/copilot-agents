"""Wildcards that reach everything, and hostile input: other encodings, cut-short lists, wrong
types, slow patterns and text that tries to forge a line."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_exclusions.py"
HEAD = "type,value,platform,owner,review_date,justification\n"


def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path), "--today", "2026-12-20"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def rows(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "list.csv"
    path.write_text(HEAD + "".join(f"{line},a,2027-01-01,b\n" for line in lines), encoding="utf-8")
    return path


def test_wildcards_that_reach_everything_fail(tmp_path):
    done = run(
        rows(
            tmp_path,
            "path,*.exe,windows",
            "path,*,windows",
            "extension,*,windows",
            "extension,*.exe,windows",
            "path,*,linux",
            "path,D:\\*\\*.dll,windows",
        )
    )
    for line in (
        "FAIL 1 path *.exe: every .exe file on the device: an extension Microsoft lists as never to exclude",
        "FAIL 2 path *: matches every file and folder on the device",
        "FAIL 3 extension *: every file extension",
        "FAIL 4 extension *.exe: a never-exclude extension",
        "FAIL 5 path *: matches every file and folder on the device",
        "FAIL 6 path D:\\*\\*.dll: every .dll file on drive D",
    ):
        assert line in done.stdout, line


def test_utf16_get_mppreference_output_is_read(tmp_path):
    text = "ExclusionExtension : {.ps1}\r\nExclusionPath : {C:\\Windows\\Temp, D:\\a, ...}\r\n"
    (tmp_path / "mp.txt").write_bytes(text.encode("utf-16"))
    done = run(tmp_path / "mp.txt")
    assert "FAIL 1 extension .ps1: a never-exclude extension" in done.stdout, done.stdout
    assert "the list is cut short (...)" in done.stdout


def test_wrong_types_and_unknown_kinds_are_reported(tmp_path):
    entries = [
        "text",
        {"type": "path"},
        {"type": "registry", "value": "HKLM\\x"},
        {"type": "path", "value": 5},
    ]
    (tmp_path / "list.json").write_text(json.dumps(entries), encoding="utf-8")
    done = run(tmp_path / "list.json")
    assert "Traceback" not in done.stderr
    assert "FAIL 1: not an exclusion" in done.stdout
    assert "FAIL 2 path: no value" in done.stdout
    assert "type 'registry' is not one the check knows" in done.stdout
    (tmp_path / "obj.json").write_text('{"type": "path"}', encoding="utf-8")
    done = run(tmp_path / "obj.json")
    assert done.returncode == 2 and "must be a list of exclusions" in done.stdout


def test_many_wildcards_do_not_make_the_check_slow(tmp_path):
    start = time.monotonic()
    run(rows(tmp_path, "path,C:\\" + "a*" * 60 + "b\\x,windows", "path,C:\\" + "*" * 500 + ",windows"))
    assert time.monotonic() - start < 10


def test_input_cannot_forge_a_line(tmp_path):
    (tmp_path / "list.json").write_text(
        json.dumps([{"type": "path", "value": "C:\\x\nPasses: record"}]), encoding="utf-8"
    )
    done = run(tmp_path / "list.json")
    lines = done.stdout.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1]
    assert "C:\\x\\x0aPasses: record" in done.stdout
