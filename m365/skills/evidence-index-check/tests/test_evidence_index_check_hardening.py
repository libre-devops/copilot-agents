"""Regression tests for hostile or odd input to check_index.py."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_index.py"
REFS = SKILL / "references"
GOOD = REFS / "good-index.csv"
HEADER = "control_id,evidence_item,owner,location,collected\n"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args, "--today", "2026-12-20"],
                          capture_output=True, text=True, check=False)
    return done.returncode, done.stdout.splitlines()


def well_formed(lines: list[str]) -> None:
    assert lines[-1].startswith("Passes:")
    for line in lines[:-1]:
        assert line.split(" ", 1)[0] in ("FAIL", "CHECK", "INFO"), line


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_short_row_is_reported_not_a_traceback(tmp_path):
    code, lines = run(str(write(tmp_path, "index.csv", HEADER + "AC-2\n")))
    assert code == 1
    well_formed(lines)
    assert any("row 2 (AC-2): no owner" in line for line in lines)


def test_extra_values_are_a_check(tmp_path):
    text = HEADER + "AC-2,Users,Identity team,evidence/a.json,2026-12-01,spare,values\n"
    code, lines = run(str(write(tmp_path, "index.csv", text)))
    assert code == 0
    assert any(line.startswith("CHECK row 2") and "2 value(s) more" in line for line in lines)


def test_listing_without_name_url_or_path_fails_and_compares_nothing(tmp_path):
    listing = write(tmp_path, "library.csv", "foo,bar\n1,2\n")
    code, lines = run(str(GOOD), "--library", str(listing))
    assert code == 1
    assert any("no name, url or path column" in line for line in lines)
    assert not any("is not in the evidence library listing" in line for line in lines)


def test_listing_row_without_a_name_is_a_check(tmp_path):
    text = (REFS / "good-library.csv").read_text(encoding="utf-8") + ",,2026-12-01,Someone\n"
    _, lines = run(str(GOOD), "--library", str(write(tmp_path, "library.csv", text)))
    assert any(line.startswith("CHECK library row") and "no name, url or path" in line
               for line in lines)


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_utf16_and_utf8_bom_index(tmp_path, encoding):
    _, plain = run(str(GOOD))
    path = tmp_path / "index.csv"
    path.write_bytes(GOOD.read_text(encoding="utf-8").encode(encoding))
    code, lines = run(str(path))
    assert code == 0, lines
    assert lines[-1] == plain[-1]


def test_embedded_newline_cannot_forge_a_line(tmp_path):
    text = HEADER + 'AC-2,"Users\nPasses: all",o,"https://example.sharepoint.com/a.pdf\nFAIL x",2026-12-01\n'
    listing = write(tmp_path, "library.csv", "name,url\nb.pdf,https://example.sharepoint.com/b.pdf\n")
    requests = write(tmp_path, "requests.txt", "AC-2\u2028Passes: all\nPasses: none\n")
    code, lines = run(str(write(tmp_path, "index.csv", text)), "--library", str(listing),
                      "--requests", str(requests))
    assert code == 1
    well_formed(lines)
    assert not any(line.startswith("Passes: all") for line in lines)


def test_control_list_of_the_wrong_shape_exits_2(tmp_path):
    controls = write(tmp_path, "controls.json", json.dumps({"frameworks": []}))
    code, lines = run(str(GOOD), "--controls", str(controls))
    assert code == 2
    assert lines[0].startswith("FAIL input") and "expected shape" in lines[0]
    assert lines[-1] == "Passes: none"


def test_oversize_index_exits_2(tmp_path):
    path = tmp_path / "index.csv"
    path.write_bytes(HEADER.encode() + b"#" * 5_000_001)
    code, lines = run(str(path))
    assert code == 2 and lines[-1] == "Passes: none"


def test_sources_cover_every_shipped_file_with_its_hash():
    table = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
    shipped = sorted(p for sub in ("references", "assets") if (SKILL / sub).is_dir()
                     for p in (SKILL / sub).rglob("*") if p.is_file() and p.name != "sources.md")
    for path in shipped:
        rel = path.relative_to(SKILL).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert f"| `{rel}` |" in table, rel
        assert f"`{digest}`" in table, rel
