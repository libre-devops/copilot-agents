"""The command line behind security-copilot.just, on a copy of the fixture repository."""

from __future__ import annotations

import pytest
from sca.__main__ import main
from sca_helpers import REPO


def test_render_lint_package_round_trip(repo, capsys):
    assert main(["--root", str(repo), "render", "--profile", "default"]) == 0
    assert main(["--root", str(repo), "render", "--profile", "lab"]) == 0
    assert "removed GetSignInContext" in capsys.readouterr().out
    assert main(["--root", str(repo), "lint", "--profile", "default"]) == 0
    assert "OK    0 errors, 0 warnings" in capsys.readouterr().out
    assert main(["--root", str(repo), "package", "--profile", "lab"]) == 0
    assert (repo / "dist" / "lab" / "security-copilot" / "fixture-triage-1.2.0-store.zip").is_file()
    assert main(["--root", str(repo), "render", "--profile", "default", "--test"]) == 0
    assert (repo / "build" / "test" / "default" / "fixture-triage" / "tables.json").is_file()


def test_lint_fails_on_errors(repo, capsys):
    assert main(["--root", str(repo), "lint", "--profile", "default"]) == 1
    assert "AgentManifest.yaml: missing" in capsys.readouterr().out


def test_unknown_profile_is_an_error(repo, capsys):
    assert main(["--root", str(repo), "render", "--profile", "nope"]) == 1
    assert "profile 'nope' not found" in capsys.readouterr().err


def test_test_command_runs_ldo_per_agent_and_for_datasets(repo, capsys, tmp_path):
    assert main(["--root", str(repo), "render", "--profile", "default", "--test"]) == 0
    log = tmp_path / "calls.txt"
    fake = tmp_path / "fake-ldo"
    fake.write_text(f'#!/bin/sh\necho "$@" >> {log}\n', encoding="utf-8")
    fake.chmod(0o755)
    assert (
        main(
            [
                "--root",
                str(repo),
                "test",
                "--profile",
                "default",
                "--ldo",
                str(fake),
                "--engine",
                "http://127.0.0.1:1",
            ]
        )
        == 0
    )
    calls = log.read_text(encoding="utf-8").splitlines()
    assert len(calls) == 2
    assert calls[0].startswith("copilot test build/test/default/fixture-triage/GetOpenAlerts.kql")
    assert "--tests security-copilot/agents/fixture-triage/tests" in calls[0]
    assert "--tables build/test/default/fixture-triage/tables.json --engine http://127.0.0.1:1" in calls[0]
    assert "--tests datasets/tests --tables build/test/default/datasets/tables.json" in calls[1]


def test_test_command_fails_when_ldo_fails(repo, tmp_path):
    assert main(["--root", str(repo), "render", "--profile", "default", "--test"]) == 0
    fake = tmp_path / "failing-ldo"
    fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    fake.chmod(0o755)
    assert main(["--root", str(repo), "test", "--profile", "default", "--ldo", str(fake)]) == 1


def test_emulator_reuses_an_engine_that_answers(monkeypatch, capsys):
    import sca.__main__ as cli

    monkeypatch.setattr(cli, "_engine_up", lambda engine: True)
    assert main(["emulator", "--port", "8083"]) == 0
    assert "already answering at http://127.0.0.1:8083" in capsys.readouterr().out


def test_sops_command():
    assert main(["--root", str(REPO), "sops"]) == 0


@pytest.mark.parametrize("command", ["render", "lint", "package", "test"])
def test_every_command_has_help(command, capsys):
    with pytest.raises(SystemExit) as exc:
        main([command, "--help"])
    assert exc.value.code == 0
