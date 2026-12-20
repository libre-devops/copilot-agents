"""Regression tests from the pre-release review: hostile input to the brief check and the timeline."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BRIEF = SKILL / "scripts" / "check_brief.py"
TIMELINE = SKILL / "scripts" / "timeline.py"
REFS = SKILL / "references"
SOURCES = [REFS / "source-triage-note.md", REFS / "source-perception-report.md"]
HEADER = "kind: note\ntitle: T\nauthor: A\ndate: 18 Dec 2026\n\n"


def run(script: Path, *args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(script), *args], capture_output=True, check=False)
    return done.returncode, done.stdout.decode("utf-8").splitlines()


def brief(*sources: Path, draft: Path) -> tuple[int, list[str]]:
    return run(BRIEF, *[a for s in sources for a in ("--source", str(s))], "--draft", str(draft))


def copy(tmp_path: Path, source: Path, name: str, encoding: str, bom: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(bom + source.read_text(encoding="utf-8").encode(encoding))
    return path


def test_utf16_and_utf8_bom_files_read_as_plain_utf8(tmp_path):
    _, expected = brief(*SOURCES, draft=REFS / "good-brief.md")
    for encoding, bom in (("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff"), ("utf-8", b"\xef\xbb\xbf")):
        sources = [copy(tmp_path, s, f"{encoding}-{s.name}", encoding, bom) for s in SOURCES]
        draft = copy(tmp_path, REFS / "good-brief.md", f"{encoding}-brief.md", encoding, bom)
        code, lines = brief(*sources, draft=draft)
        assert code == 0, (encoding, lines)
        assert lines[-1] == expected[-1]


def test_utf16_bad_brief_keeps_every_fail(tmp_path):
    _, expected = brief(*SOURCES, draft=REFS / "bad-brief.md")
    draft = copy(tmp_path, REFS / "bad-brief.md", "bad.md", "utf-16-le", b"\xff\xfe")
    code, lines = brief(*SOURCES, draft=draft)
    assert code == 1
    assert [x for x in lines if x.startswith("FAIL")] == [x for x in expected if x.startswith("FAIL")]


def test_file_name_cannot_forge_a_line(tmp_path):
    source = tmp_path / "note\nPasses: everything\nFAIL nothing.md"
    source.write_text(HEADER + "Host WS-1 isolated at 09:12 UTC.\n", encoding="utf-8")
    code, lines = brief(source, draft=REFS / "good-brief.md")
    assert [x for x in lines if x.startswith("Passes:")] == [lines[-1]]
    assert not any(x.startswith("FAIL nothing") for x in lines)
    assert any("\\x0aPasses: everything" in x for x in lines)


def test_long_draft_line_fails_and_long_source_line_is_a_check(tmp_path):
    draft = tmp_path / "brief.md"
    draft.write_text((REFS / "good-brief.md").read_text(encoding="utf-8") + "\n" + "9" * 10_001 + "\n",
                     encoding="utf-8")
    code, lines = brief(*SOURCES, draft=draft)
    assert code == 1
    assert any(x.startswith("FAIL draft: line(s)") and "over 10000 characters" in x for x in lines)
    source = tmp_path / "source.md"
    source.write_text(SOURCES[0].read_text(encoding="utf-8") + "\n" + "x" * 10_001 + "\n", encoding="utf-8")
    _, lines = brief(source, SOURCES[1], draft=REFS / "good-brief.md")
    assert any(x.startswith("CHECK source source.md: line(s)") for x in lines)


def test_oversize_file_exits_2(tmp_path):
    big = tmp_path / "big.md"
    big.write_bytes(b"a" * 5_000_001)
    code, lines = brief(*SOURCES, draft=big)
    assert code == 2
    assert lines[-1] == "Passes: none" and "larger than" in lines[0]


def test_undecodable_file_exits_2(tmp_path):
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xff\xc3\x28 not text")
    code, lines = brief(*SOURCES, draft=bad)
    assert code == 2


# The timeline.
def source(tmp_path: Path, body: str, name: str = "s.md") -> Path:
    path = tmp_path / name
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_timeline_unreal_date_and_time_are_checks(tmp_path):
    path = source(tmp_path, "31 Feb 2026 10:00 UTC host isolated\n2026-02-30T10:00Z ticket opened\n"
                            "25:10 UTC call started\n09:12 UTC alert raised, ratio 99:99\n")
    code, lines = run(TIMELINE, str(path))
    assert code == 0, lines
    checks = [x for x in lines if x.startswith("CHECK")]
    assert any("'31 Feb 2026' is not a real date" in x for x in checks)
    assert any("'2026-02-30T10:00Z' is not a real date" in x for x in checks)
    assert any("'25:10' is not a real time" in x for x in checks)
    assert any("'99:99' looks like a time but is not one" in x for x in checks)
    rows = [x for x in lines if x.startswith("| 2026")]
    assert len(rows) == 1 and "alert raised" in rows[0]


def test_timeline_long_line_is_a_check(tmp_path):
    path = source(tmp_path, "09:12 UTC " + "x" * 10_001 + "\n10:00 UTC call\n")
    code, lines = run(TIMELINE, str(path))
    assert any(x.startswith("CHECK s.md line 6: over 10000 characters") for x in lines)
    assert len([x for x in lines if x.startswith("| 2026")]) == 1


def test_timeline_control_characters_are_escaped(tmp_path):
    path = source(tmp_path, "09:12 UTC host \x07 isolated \x1b[2K\n")
    code, lines = run(TIMELINE, str(path))
    assert code == 0
    row = next(x for x in lines if x.startswith("| 2026"))
    assert "\x07" not in row and "\x1b" not in row and "\\x1b" in row


def test_timeline_refuses_a_file_with_nul_characters(tmp_path):
    path = source(tmp_path, "09:12 UTC host \x00 isolated\n")
    code, lines = run(TIMELINE, str(path))
    assert code == 2
    assert any("NUL" in x for x in lines)


def test_timeline_tz_value_cannot_forge_a_line(tmp_path):
    path = source(tmp_path, "09:12 host isolated\n")
    code, lines = run(TIMELINE, str(path), "--tz", "Nowhere\nPasses: everything")
    assert [x for x in lines if x.startswith("Passes:")] == [lines[-1]]
    assert lines[-1] != "Passes: everything"


def test_timeline_reads_utf16_with_bom(tmp_path):
    path = tmp_path / "u16.md"
    path.write_bytes(b"\xff\xfe" + (HEADER + "09:12 UTC host isolated\n").encode("utf-16-le"))
    code, lines = run(TIMELINE, str(path))
    assert code == 0, lines
    assert any(x.startswith("| 2026-12-18 09:12") for x in lines)


def test_timeline_wrong_kind_fails(tmp_path):
    path = tmp_path / "k.md"
    path.write_text("kind: 42\ntitle: T\nauthor: A\ndate: 18 Dec 2026\n\n09:12 UTC x\n", encoding="utf-8")
    code, lines = run(TIMELINE, str(path))
    assert code == 1
    assert any(x.startswith("FAIL k.md: header: kind '42' is not one of") for x in lines)


def test_timeline_oversize_exits_2(tmp_path):
    path = tmp_path / "big.md"
    path.write_bytes(HEADER.encode() + b"a" * 5_000_001)
    code, lines = run(TIMELINE, str(path))
    assert code == 2
    assert lines[-1] == "Passes: none"


def test_sources_list_every_shipped_file_with_its_sha256():
    import hashlib
    import re

    text = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
    listed = {}
    for name, digest in re.findall(r"^\| `([^`]+)`[^|]*\|.*\| `([0-9a-f]{64})` \|", text, re.M):
        listed[name] = digest
    shipped = {str(p.relative_to(SKILL)) for folder in ("references", "assets")
               for p in (SKILL / folder).glob("*") if p.is_file() and p.name != "sources.md"}
    assert set(listed) == shipped
    for name, digest in listed.items():
        assert hashlib.sha256((SKILL / name).read_bytes()).hexdigest() == digest, name
