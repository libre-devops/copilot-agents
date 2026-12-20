"""Tests for the powershell-script-check skill: the check over its examples, and the reader."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_powershell.py"
REFS = SKILL / "references"
RULES = json.loads((REFS / "powershell-rules.json").read_text(encoding="utf-8"))
ALL_GROUPS = ("Passes: naming, binding and help, parameters, should process, preamble, secrets, aliases, "
              "output and errors")


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def write(tmp_path: Path, name: str, text: str) -> str:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def script_module():
    spec = importlib.util.spec_from_file_location("check_powershell", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_good_script_passes():
    code, out = run(str(REFS / "good-script.txt"), "--prefix", "Hw")
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1] == ALL_GROUPS


def test_bad_script_fails_for_each_mistake():
    code, out = run(str(REFS / "bad-script.txt"), "--prefix", "Hw")
    assert code == 1
    for line in [
        "FAIL bad-script.txt:8 Fetch-HwStorageAccounts: Fetch is not an approved verb",
        "FAIL bad-script.txt:14 Create-Report: Create is not an approved verb: use New",
        "FAIL bad-script.txt:8 Fetch-HwStorageAccounts: no [CmdletBinding()]",
        "help has no .SYNOPSIS, .DESCRIPTION, .EXAMPLE",
        "FAIL bad-script.txt:23 Remove-HwStaleBlob -Name: no .PARAMETER help",
        "Remove-HwStaleBlob: Remove changes state but there is no SupportsShouldProcess",
        "Set-HwTag: SupportsShouldProcess without a $PSCmdlet.ShouldProcess() gate",
        "FAIL bad-script.txt:2 script -Environment: no type",
        "FAIL bad-script.txt:3 script -Password: typed string: use [SecureString] or [PSCredential]",
        "no Set-StrictMode -Version Latest at the top",
        "no $ErrorActionPreference at the top",
        "FAIL bad-script.txt:40 clientSecret: a literal secret",
        "FAIL bad-script.txt:42: a literal key, signature or private key",
        "FAIL bad-script.txt:41 ConvertTo-SecureString: -AsPlainText puts the secret in the script",
        "FAIL bad-script.txt:10 gci: an alias for Get-ChildItem",
        "FAIL bad-script.txt:10 ?: an alias for Where-Object",
        "FAIL bad-script.txt:10 %: an alias for ForEach-Object",
        "FAIL bad-script.txt:18 ls: an alias for Get-ChildItem on Windows only: Linux and macOS run the "
        "native command",
        "FAIL bad-script.txt:44 Invoke-Expression: runs a string as code",
        "FAIL bad-script.txt:50 catch: an empty catch block",
        "CHECK bad-script.txt:8 Fetch-HwStorageAccounts: HwStorageAccounts looks plural",
        "CHECK bad-script.txt:14 Create-Report: the noun does not start with Hw",
        "CHECK bad-script.txt:36 Invoke-HwCleanup: calls Remove-Item without SupportsShouldProcess",
        "CHECK bad-script.txt:6 Install-Module: no exact version",
        "CHECK bad-script.txt:11 Format-Table: formats inside a function",
        "CHECK bad-script.txt:17 Write-Host: Write-Host cannot be captured",
        "CHECK bad-script.txt:36 -ErrorAction: SilentlyContinue hides every error",
        "CHECK bad-script.txt:37 $?: use try and catch",
        "CHECK bad-script.txt:37 $global:CleanupDone: sets a global variable",
        "CHECK bad-script.txt:47 `: a backtick line continuation",
    ]:
        assert line in out, line
    assert out.splitlines()[-1] == "Passes: none"


def test_every_quoted_rule_is_on_record():
    _, out = run(str(REFS / "bad-script.txt"), "--prefix", "Hw")
    rules = re.findall(r"\[([A-Za-z-]+): \"", out)
    assert rules
    for rule in rules:
        assert rule in RULES["quotes"], rule


def test_module_kind_exports_and_preamble(tmp_path):
    text = (
        "function Get-HwThing {\n"
        "    <#\n    .SYNOPSIS\n        a\n    .DESCRIPTION\n        b\n    .EXAMPLE\n        c\n"
        "    .OUTPUTS\n        d\n    #>\n"
        "    [CmdletBinding()]\n    param()\n    Get-Date\n}\n"
        "function Get-Other {\n"
        "    <#\n    .SYNOPSIS\n        a\n    .DESCRIPTION\n        b\n    .EXAMPLE\n        c\n"
        "    .OUTPUTS\n        d\n    #>\n"
        "    [CmdletBinding()]\n    param()\n    Set-StrictMode -Version Latest\n"
        "    $ErrorActionPreference = 'Stop'\n    sc out.txt 'x'\n}\n"
        "Export-ModuleMember -Function Get-HwThing, Get-Other\n"
    )
    code, out = run(write(tmp_path, "Hw.psm1", text), "--prefix", "Hw")
    assert "INFO Hw.psm1: module, 2 function(s)" in out
    assert "FAIL Hw.psm1:16 Get-Other: the noun does not start with Hw" in out
    assert "CHECK Hw.psm1:1 Get-HwThing: no Set-StrictMode -Version Latest or $ErrorActionPreference" in out
    assert "Get-Other: no Set-StrictMode" not in out
    assert "sc: an alias for Set-Content in Windows PowerShell 5.1 only" in out


def test_markdown_blocks_strings_and_comments(tmp_path):
    text = (
        "Some prose naming ls and gci.\n\n"
        "```powershell\n"
        "Set-StrictMode -Version Latest\n$ErrorActionPreference = 'Stop'\n"
        "$note = 'ls | % { gci }'  # ls in a comment\n"
        "$text = @'\nsort and gci in a here-string\n'@\n"
        "$hash = @{ sort = 1; type = 'x' }\n"
        "```\n\n"
        "```pwsh\n"
        "dir\n"
        "```\n"
    )
    code, out = run(write(tmp_path, "answer.md", text))
    assert "INFO answer.md block 1: script, 0 function(s)" in out
    assert "answer.md block 1:" not in out.replace("INFO answer.md block 1", "")
    assert "FAIL answer.md block 2:1 dir: an alias for Get-ChildItem" in out


def test_help_before_keyword_inline_params_and_show_verb(tmp_path):
    text = (
        "Set-StrictMode -Version Latest\n$ErrorActionPreference = 'Stop'\n"
        "<#\n.SYNOPSIS\n    a\n.DESCRIPTION\n    b\n.PARAMETER Message\n    c\n"
        ".EXAMPLE\n    d\n.OUTPUTS\n    e\n#>\n"
        "function Show-HwBanner {\n    [CmdletBinding()]\n    param([string]$Message)\n"
        "    Write-Host $Message -ForegroundColor Green\n}\n"
        "function Get-HwPair([string]$Left) {\n    $Left\n}\n"
    )
    _, out = run(write(tmp_path, "banner.ps1", text))
    assert "Show-HwBanner" not in out
    assert "Get-HwPair: parameters after the name: use a param() block" in out
    assert "Get-HwPair: no [CmdletBinding()]" in out


def test_unreadable_path_exits_2(tmp_path):
    code, out = run(str(tmp_path / "missing.ps1"))
    assert code == 2
    assert out.splitlines()[-1] == "Passes: " + ALL_GROUPS.removeprefix("Passes: ")


def test_reader_masks_strings_and_comments():
    module = script_module()
    src = module.Source("x", "Write-Output \"a $(Get-Date -Format 'yyyy') b\" # note\n'it''s'\n", "script")
    assert "Get-Date" not in src.code and "note" not in src.code
    assert [raw for _, _, raw in src.strings] == ["\"a $(Get-Date -Format 'yyyy') b\"", "'it''s'"]
    assert [word for _, word, _ in module.commands(src)] == ["Write-Output"]


def test_references_record_their_sources():
    for key, source in RULES["sources"].items():
        assert source["url"].startswith("https://"), key
        assert source["licence"] in ("MIT", "CC BY 4.0"), key
        assert len(source["sha256"]) == 64, key
    assert len(RULES["verbs"]) >= 90
    assert RULES["state_changing_verbs"] and RULES["password_names"] and RULES["reserved_verbs"]
    assert {a["where"] for a in RULES["aliases"]} == {"all", "windows", "windows-powershell"}
