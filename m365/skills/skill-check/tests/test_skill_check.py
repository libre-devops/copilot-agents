"""Tests for the skill-check skill: SKILL.md files, listings, folders and zips."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_skill.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith(("FAIL", "CHECK"))]


def make_skill(root: Path, name: str = "ticket-summary") -> Path:
    folder = root / name
    (folder / "scripts").mkdir(parents=True)
    (folder / "references").mkdir()
    text = (REFS / "good-SKILL.md").read_text(encoding="utf-8").replace("ticket-summary", name)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    (folder / "scripts" / "summarise.py").write_text("import json\nprint('ok')\n", "utf-8")
    (folder / "references" / "format.md").write_text("# Format\n", encoding="utf-8")
    return folder


def test_good_skill_md_passes():
    code, lines = run(str(REFS / "good-SKILL.md"), "--folder-name", "ticket-summary")
    assert code == 0, lines
    assert not findings(lines)
    assert lines[-1].startswith("Passes: front matter")


def test_bad_skill_md_fails_for_each_defect():
    code, lines = run(str(REFS / "bad-SKILL.md"), "--folder-name", "ticket-summary")
    text = "\n".join(lines)
    assert code == 1
    for expected in ("name 'Ticket_Summary--'", "description must be non-empty",
                     "compatibility must be 1 to 500", "metadata must map strings to strings",
                     "front matter key 'tags'"):
        assert expected in text, expected


def test_name_must_match_folder():
    code, lines = run(str(REFS / "good-SKILL.md"), "--folder-name", "other-name")
    assert code == 1
    assert any("must match the folder name 'other-name'" in line for line in lines)


def test_good_listing_passes():
    code, lines = run(str(REFS / "good-listing.tsv"), "--folder-name", "ticket-summary")
    assert code == 0, lines
    assert not findings(lines)


def test_bad_listing_fails_for_each_defect():
    code, lines = run(str(REFS / "bad-listing.tsv"))
    text = "\n".join(lines)
    assert code == 1
    for expected in ("tests: a development folder", "no SKILL.md", "path leaves the skill folder",
                     "README: file type no extension", "file type .bin", "Agent Builder allows 25",
                     "4 folders deep", "a script outside scripts/"):
        assert expected in text, expected
    assert any(line.startswith("CHECK") and "3 folders deep" in line for line in lines)
    assert any(line.startswith("CHECK") and "limited to 10 MB" in line for line in lines)


def test_folder_passes_and_flags_network(tmp_path):
    folder = make_skill(tmp_path)
    code, lines = run(str(folder))
    assert code == 0 and not findings(lines), lines
    (folder / "scripts" / "fetch.py").write_text("import urllib.request\n", encoding="utf-8")
    code, lines = run(str(folder))
    assert code == 0
    assert any("fetch.py: uses the network" in line for line in lines)


def test_source_mode_skips_development_folders(tmp_path):
    folder = make_skill(tmp_path)
    (folder / "tests").mkdir()
    (folder / "tests" / "test_x.py").write_text("", encoding="utf-8")
    assert run(str(folder))[0] == 1
    code, lines = run(str(folder), "--source")
    assert code == 0, lines


def test_folder_of_skills_counts_across_skills(tmp_path):
    for n in range(9):
        make_skill(tmp_path, f"skill-{n}")
    code, lines = run(str(tmp_path))
    assert code == 1
    assert any("9 skills; an agent takes at most 8" in line for line in lines)


def test_zip_with_top_folder(tmp_path):
    folder = make_skill(tmp_path)
    archive = tmp_path / "package.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for p in folder.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(tmp_path).as_posix())
    code, lines = run(str(archive))
    assert code == 0 and not findings(lines), lines


def test_zip_without_top_folder_uses_folder_name(tmp_path):
    folder = make_skill(tmp_path)
    archive = tmp_path / "upload.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for p in folder.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(folder).as_posix())
    assert run(str(archive))[0] == 1
    code, lines = run(str(archive), "--folder-name", "ticket-summary")
    assert code == 0, lines


def test_unreadable_zip_exits_2(tmp_path):
    archive = tmp_path / "broken.zip"
    archive.write_text("not a zip", encoding="utf-8")
    code, lines = run(str(archive))
    assert code == 2
    assert lines[-1] == "Passes: none"


def test_rules_record_their_sources():
    rules = json.loads((REFS / "skill-rules.json").read_text(encoding="utf-8"))
    assert rules["read"] and all(len(s["sha256"]) == 64 for s in rules["sources"])
    assert rules["microsoft"]["skill_md_max_chars"] == 20000
    assert ".py" in rules["microsoft"]["script_types"]
    assert rules["agent_skills"]["description_max"] == 1024
