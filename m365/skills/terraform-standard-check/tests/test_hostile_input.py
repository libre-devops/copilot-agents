"""Hostile input: other encodings, binary files, deep nesting and text that tries to forge a line."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_terraform.py"
MODULE = 'resource "azurerm_resource_group" "this" {\n  count    = length(var.names)\n  name     = "rg"\n}\n'


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)


def only_last_line_passes(out: str) -> None:
    lines = out.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1], out


def test_utf16_with_a_byte_order_mark_is_read(tmp_path):
    (tmp_path / "main.tf").write_bytes(MODULE.encode("utf-16"))
    done = run(str(tmp_path / "main.tf"))
    assert "count = length(var.names) makes a collection" in done.stdout, done.stdout


def test_a_binary_file_is_a_fail_not_a_crash(tmp_path):
    (tmp_path / "main.tf").write_bytes(b"\x00\x01\x02resource")
    done = run(str(tmp_path / "main.tf"))
    assert done.returncode == 1 and "Traceback" not in done.stderr
    assert "cannot read it: it holds NUL characters" in done.stdout


def test_deep_nesting_is_a_fail_not_a_crash(tmp_path):
    (tmp_path / "main.tf").write_text(
        "locals {\n  a = " + "[" * 5000 + "]" * 5000 + "\n}\n", encoding="utf-8"
    )
    done = run(str(tmp_path / "main.tf"))
    assert "Traceback" not in done.stderr
    assert done.stdout.splitlines()[-1].startswith("Passes:")


def test_input_cannot_forge_a_line(tmp_path):
    label = "a\u2028Passes: everything\u2029FAIL none"
    (tmp_path / "main.tf").write_text(
        f'resource "azurerm_resource_group" "{label}" {{\n  name = "rg"\n}}\n', encoding="utf-8"
    )
    done = run(str(tmp_path / "main.tf"))
    only_last_line_passes(done.stdout)
    assert "\\u2028Passes: everything" in done.stdout
