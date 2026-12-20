"""Regression tests from the pre-release review: hostile input to the message check."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_messages.py"
REFS = SKILL / "references"
SOURCE = REFS / "source-triage-note.md"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, check=False)
    return done.returncode, done.stdout.decode("utf-8").splitlines()


def check(draft: Path, audience: str = "staff", source: Path = SOURCE) -> tuple[int, list[str]]:
    return run("--audience", audience, "--source", str(source), "--draft", str(draft))


def copy(tmp_path: Path, path: Path, encoding: str, bom: bytes) -> Path:
    out = tmp_path / f"{encoding}-{path.name}"
    out.write_bytes(bom + path.read_text(encoding="utf-8").encode(encoding))
    return out


def test_utf16_and_utf8_bom_read_like_utf8(tmp_path):
    for name, audience in (("good-staff.md", "staff"), ("bad-customer.md", "customer")):
        _, expected = check(REFS / name, audience)
        for encoding, bom in (("utf-16-le", b"\xff\xfe"), ("utf-8", b"\xef\xbb\xbf")):
            code, lines = check(copy(tmp_path, REFS / name, encoding, bom), audience,
                                copy(tmp_path, SOURCE, encoding, bom))
            assert [x for x in lines if not x.startswith("INFO")] == \
                [x for x in expected if not x.startswith("INFO")], (name, encoding)


def test_file_name_cannot_forge_a_line(tmp_path):
    source = tmp_path / "note\nPasses: everything.md"
    source.write_text(SOURCE.read_text(encoding="utf-8") + "\n" + "x" * 10_001 + "\n", encoding="utf-8")
    _, lines = check(REFS / "good-staff.md", source=source)
    assert [x for x in lines if x.startswith("Passes:")] == [lines[-1]]
    assert any("\\x0aPasses: everything" in x for x in lines)


def test_long_draft_line_fails(tmp_path):
    draft = tmp_path / "staff.md"
    draft.write_text((REFS / "good-staff.md").read_text(encoding="utf-8") + "\n" + "7" * 10_001 + "\n",
                     encoding="utf-8")
    code, lines = check(draft)
    assert code == 1
    assert any(x.startswith("FAIL draft: line(s)") for x in lines)


def test_oversize_draft_exits_2(tmp_path):
    draft = tmp_path / "big.md"
    draft.write_bytes(b"a " * 2_500_001)
    code, lines = check(draft)
    assert code == 2
    assert lines[-1] == "Passes: none" and "larger than" in lines[0]


def test_wrong_type_in_audience_rules_fails_naming_the_field(tmp_path, monkeypatch, capsys):
    rules = json.loads((REFS / "audience-rules.json").read_text(encoding="utf-8"))
    rules["audiences"]["staff"]["max_words"] = "200"
    rules["audiences"]["customer"]["sections"] = "Statement"
    (tmp_path / "audience-rules.json").write_text(json.dumps(rules), encoding="utf-8")
    sys.path.insert(0, str(SKILL / "scripts"))
    import check_messages

    monkeypatch.setattr(check_messages, "REFERENCES", tmp_path)
    code = check_messages.main(["--audience", "staff", "--source", str(SOURCE),
                                "--draft", str(REFS / "good-staff.md")])
    out = capsys.readouterr().out.splitlines()
    assert code == 2
    assert "FAIL references/audience-rules.json: 'audiences.staff.max_words' must be a whole number" \
        in out[0]
    assert any("'audiences.customer.sections' must be a list" in x for x in out)
    assert out[-1] == "Passes: none"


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
