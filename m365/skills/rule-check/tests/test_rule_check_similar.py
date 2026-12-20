"""Tests for find_similar.py: duplicate rules score high, unrelated rules low."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "find_similar.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def write(folder: Path, name: str, query: str) -> Path:
    path = folder / name
    path.write_text(query, encoding="utf-8")
    return path


def test_same_rule_in_another_layout_is_a_check():
    code, out = run(str(REFS / "good-sentinel-rule.yaml"), str(REFS / "good-sentinel-arm.json"))
    assert code == 0
    assert "CHECK" in out and "SigninLogs" in out
    assert out.strip().splitlines()[-1] == "Passes: none"


def test_unrelated_query_is_info(tmp_path):
    new = write(tmp_path, "new.kql", 'DeviceProcessEvents\n| where FileName =~ "certutil.exe"\n'
                '| where ProcessCommandLine has "urlcache"\n')
    other = write(tmp_path, "other.kql", 'EmailEvents\n| where Subject has "invoice"\n')
    code, out = run(str(new), str(other))
    assert code == 0
    assert "CHECK" not in out
    assert "INFO" in out and out.strip().splitlines()[-1] == "Passes: no close match"


def test_folder_is_searched_and_the_new_rule_skipped(tmp_path):
    new = write(tmp_path, "new.kql", 'DeviceProcessEvents\n| where FileName =~ "certutil.exe"\n'
                '| where ProcessCommandLine has "urlcache"\n')
    write(tmp_path, "near.kql", 'DeviceProcessEvents\n| where FileName =~ "certutil.exe"\n'
          '| where ProcessCommandLine has_any ("urlcache", "verifyctl")\n')
    write(tmp_path, "notes.yaml", "title: no query here\n")
    code, out = run(str(new), str(tmp_path))
    assert code == 0
    assert "near.kql" in out and "CHECK" in out
    assert "new.kql" not in out.replace(str(new), "")
    assert "1 file(s) without one" in out


def test_unreadable_new_rule(tmp_path):
    bad = write(tmp_path, "bad.yaml", "title: no query\n")
    code, out = run(str(bad), str(REFS))
    assert code == 2
    assert out.startswith("FAIL")
