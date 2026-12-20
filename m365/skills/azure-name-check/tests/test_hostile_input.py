"""Hostile input: other encodings, binary files, long lines and text that tries to forge a line."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_names.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)


def only_last_line_passes(out: str) -> None:
    lines = out.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1], out


def test_utf16_with_a_byte_order_mark_is_read(tmp_path):
    (tmp_path / "names.txt").write_bytes("azurerm_storage_account sa-hw-uks-prd-001\n".encode("utf-16"))
    done = run("--file", str(tmp_path / "names.txt"))
    assert "'-' not allowed" in done.stdout, done.stdout


def test_unreadable_files_are_a_fail_not_a_crash(tmp_path):
    (tmp_path / "names.txt").write_bytes(b"\x00\x00binary")
    done = run("--file", str(tmp_path / "names.txt"))
    assert "Traceback" not in done.stderr
    assert "cannot read it: it holds NUL characters" in done.stdout
    done = run("--file", str(tmp_path / "missing.txt"))
    assert "Traceback" not in done.stderr and "cannot read it" in done.stdout
    (tmp_path / "long.txt").write_text("azurerm_storage_account " + "a" * 5000 + "\n", encoding="utf-8")
    done = run("--file", str(tmp_path / "long.txt"))
    assert "longer than 1000 characters" in done.stdout


def test_input_cannot_forge_a_line():
    done = run("--type", "azurerm_storage_account", "ok\nPasses: everything\nFAIL nothing")
    only_last_line_passes(done.stdout)
    assert "ok\\nPasses: everything" in done.stdout  # quoted with repr()
