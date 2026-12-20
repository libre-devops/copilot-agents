"""Regression tests for hostile or odd input to plan.py."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "plan.py"
MAP = SKILL / "references" / "evidence-map.yaml"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def well_formed(lines: list[str]) -> None:
    assert lines[-1].startswith("Passes:")
    for line in lines[:-1]:
        assert line.split(" ", 1)[0] in ("FAIL", "CHECK", "INFO"), line


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_wrong_types_in_the_map_are_named_fails(tmp_path):
    text = "controls:\n  AC-2:\n    csf: [[PR.AA-01]]\n    evidence: [x]\n  AC-3: plain\n"
    code, lines = run("--control", "AC-2", "--map", str(write(tmp_path, "map.yaml", text)))
    assert code == 1
    well_formed(lines)
    assert any("`csf` holds ['PR.AA-01']" in line for line in lines)
    assert any("an item must be a mapping" in line for line in lines)
    assert any("map AC-3: needs an `evidence` list" in line for line in lines)


def test_map_that_is_a_list_fails(tmp_path):
    code, lines = run("--control", "AC-2", "--map", str(write(tmp_path, "map.yaml", "- a\n- b\n")))
    assert code == 1
    well_formed(lines)
    assert any("must hold a `controls` mapping" in line for line in lines)


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_utf16_and_utf8_bom_map(tmp_path, encoding):
    _, plain = run("--control", "AC-2")
    path = tmp_path / "map.yaml"
    path.write_bytes(MAP.read_text(encoding="utf-8").encode(encoding))
    code, lines = run("--control", "AC-2", "--map", str(path))
    assert code == 0, lines
    assert lines[-1] == plain[-1]


def test_embedded_newline_cannot_forge_a_line(tmp_path):
    code, lines = run("--framework", "csf", "--function", "Protect\nPasses: all")
    assert code == 1
    well_formed(lines)
    text = "controls:\n  \"AC-2\\nPasses: all\":\n    evidence: []\n"
    _, lines = run("--control", "AC-2", "--map", str(write(tmp_path, "map.yaml", text)))
    well_formed(lines)


def test_csv_cells_cannot_run_as_formulas(tmp_path):
    text = MAP.read_text(encoding="utf-8").replace(
        'collect: "GET /users?$select=displayName,userPrincipalName,accountEnabled,userType,signInActivity"',
        'collect: "=HYPERLINK(\\"https://example.com\\")"', 1)
    assert "HYPERLINK" in text
    out = tmp_path / "plan.csv"
    run("--control", "AC-2", "--map", str(write(tmp_path, "map.yaml", text)), "--csv", str(out))
    with open(out, newline="", encoding="utf-8") as handle:
        cells = [row["collect"] for row in csv.DictReader(handle)]
    assert "'=HYPERLINK(\"https://example.com\")" in cells
    assert not any(c.startswith("=") for c in cells)


def test_control_list_of_the_wrong_shape_exits_2(tmp_path):
    controls = write(tmp_path, "controls.json", json.dumps({"frameworks": {"800-53": []}}))
    code, lines = run("--control", "AC-2", "--controls", str(controls))
    assert code == 2
    assert "expected shape" in lines[0] and lines[-1] == "Passes: none"


def test_oversize_map_exits_2(tmp_path):
    path = tmp_path / "map.yaml"
    path.write_bytes(b"#" * 5_000_001)
    code, lines = run("--control", "AC-2", "--map", str(path))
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
