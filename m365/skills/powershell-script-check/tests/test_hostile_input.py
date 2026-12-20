"""Hostile input: other encodings, slow patterns, unclosed strings, deep nesting and file names that
try to forge a line."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_powershell.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False, timeout=60
    )


def test_utf16_with_a_byte_order_mark_is_read(tmp_path):
    (tmp_path / "a.ps1").write_bytes("function Create-Report { param() }\n".encode("utf-16"))
    done = run(str(tmp_path / "a.ps1"))
    assert "Create is not an approved verb" in done.stdout, done.stdout


def test_many_catch_types_do_not_make_the_check_slow(tmp_path):
    text = "try { Get-Item x } catch " + "[System.IO.IOException]  " * 40 + "x\n"
    (tmp_path / "slow.ps1").write_text(text, encoding="utf-8")
    start = time.monotonic()
    run(str(tmp_path / "slow.ps1"))
    assert time.monotonic() - start < 10


def test_an_unclosed_string_is_a_fail(tmp_path):
    (tmp_path / "open.ps1").write_text('$a = "never closed\nRemove-Item x\n', encoding="utf-8")
    done = run(str(tmp_path / "open.ps1"))
    assert "a quoted string that is never closed" in done.stdout
    assert done.stdout.splitlines()[-1] == "Passes: none"


def test_deep_nesting_and_binary_files_are_fails_not_crashes(tmp_path):
    (tmp_path / "deep.ps1").write_text('"' + '$("' * 3000 + "\n", encoding="utf-8")
    done = run(str(tmp_path / "deep.ps1"))
    assert "Traceback" not in done.stderr
    (tmp_path / "bin.ps1").write_bytes(b"\x00\x01")
    done = run(str(tmp_path / "bin.ps1"))
    assert done.returncode == 2 and "NUL characters" in done.stdout


def test_a_file_name_cannot_forge_a_line(tmp_path):
    path = tmp_path / "x\nPasses: naming.ps1"
    path.write_text("function Create-Report { param() }\n", encoding="utf-8")
    done = run(str(path))
    lines = done.stdout.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1]
    assert "x\\x0aPasses: naming.ps1" in done.stdout
