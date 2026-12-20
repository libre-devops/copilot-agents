"""Hostile input: encodings, forged lines, wrong types, size, depth and slow patterns."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_hunt.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False,
                          timeout=60)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, done.stdout.splitlines()


def only_last_is_passes(lines: list[str]) -> bool:
    return lines[-1].startswith("Passes:") and not any(line.startswith("Passes:") for line in lines[:-1])


def test_utf16_and_utf8_bom_read_like_utf8(tmp_path):
    text = (REFS / "good-hunt.yaml").read_text(encoding="utf-8")
    expected = run(str(REFS / "good-hunt.yaml"))
    encoded = (("utf16.yaml", text.encode("utf-16")), ("bom.yaml", b"\xef\xbb\xbf" + text.encode("utf-8")))
    for name, data in encoded:
        path = tmp_path / name
        path.write_bytes(data)
        assert run(str(path)) == expected


def test_listed_table_cannot_forge_a_line(tmp_path):
    hunt = json.loads(json.dumps(load_good()))
    hunt["tables"].append("Fake\nPasses: all\nFAIL none")
    path = tmp_path / "hunt.json"
    path.write_text(json.dumps(hunt), encoding="utf-8")
    code, lines = run(str(path))
    assert only_last_is_passes(lines)
    assert any("'Fake\\nPasses: all\\nFAIL none'" in line for line in lines)


def test_wrong_types_do_not_crash(tmp_path):
    for key, value in (("tables", 5), ("mitre", "T1110"), ("query", ["x"])):
        hunt = load_good()
        hunt[key] = value
        path = tmp_path / "hunt.json"
        path.write_text(json.dumps(hunt), encoding="utf-8")
        code, lines = run(str(path))
        assert code == 1 and any(line.startswith(f"FAIL {key}") for line in lines), (key, lines)


def test_oversize_deep_and_undecodable_input_are_refused(tmp_path):
    for name, data, words in (("big.yaml", b"title: x\n" + b"#" * 5_000_001, "larger than"),
                              ("deep.json", b"[" * 200 + b"]" * 200, "nested deeper"),
                              ("bad.yaml", b"title: \xff\xfa", "cannot read it")):
        path = tmp_path / name
        path.write_bytes(data)
        code, lines = run(str(path))
        assert code == 2 and lines[0].startswith("FAIL file") and words in lines[0], (name, lines)


def test_long_single_line_query_is_quick(tmp_path):
    for body in ("join " * 200_000, "ago(" * 250_000):
        hunt = load_good()
        hunt["query"] = "DeviceEvents " + body
        path = tmp_path / "hunt.json"
        path.write_text(json.dumps(hunt), encoding="utf-8")
        start = time.monotonic()
        run(str(path))
        assert time.monotonic() - start < 20


def test_retention_is_a_fact_with_its_link(tmp_path):
    facts = json.loads((REFS / "hunt-facts.json").read_text(encoding="utf-8"))
    assert "quote" not in facts["days"] and "ISOC" in facts["days"]["fact"]
    hunt = load_good()
    hunt["query"] = "SigninLogs | where TimeGenerated > ago(120d)"
    path = tmp_path / "hunt.json"
    path.write_text(json.dumps(hunt), encoding="utf-8")
    code, lines = run(str(path))
    assert any("Advanced hunting reads up to 30 days" in line and "learn.microsoft.com" in line
               for line in lines)


def load_good() -> dict:
    sys.path.insert(0, str(SKILL / "scripts"))
    from yamlish import load
    return load((REFS / "good-hunt.yaml").read_text(encoding="utf-8"))
