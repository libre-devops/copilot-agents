"""Tests for the graph-permission-lookup skill over its good and bad examples."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "lookup.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def rows(out: str, call: str) -> dict[str, list[str]]:
    found = {}
    for line in out.splitlines():
        if line.startswith(f"| `{call}` |"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            found[cells[1]] = cells
    return found


def test_good_calls_pass():
    code, out = run("--file", str(REFS / "good-calls.txt"))
    assert code == 0, out
    assert "FAIL" not in out
    assert out.splitlines()[-1].startswith("Passes: all 5 calls matched a published path")


def test_manager_worked_example():
    code, out = run("GET /users/{id}/manager")
    assert code == 0, out
    found = rows(out, "GET /users/{id}/manager")
    assert found["Delegated (work or school)"][2] == "`User.Read.All`"
    assert found["Application"][2] == "`User.Read.All`"
    assert found["Application"][3] == "yes"
    assert "User.ReadWrite.All" in found["Application"][5]


def test_send_mail_application_names_exchange_rbac():
    code, out = run("POST /users/{id}/sendMail")
    assert code == 0
    assert rows(out, "POST /users/{id}/sendMail")["Application"][2] == "`Mail.Send`"
    assert "RBAC for Applications in Exchange Online" in out


def test_sites_offer_selected_scopes_and_prefer_read():
    code, out = run("GET /sites/{id}/lists/{id}/items")
    assert code == 0
    assert rows(out, "GET /sites/{id}/lists/{id}/items")["Application"][2] == "`Sites.Read.All`"
    assert "Sites.Selected" in out
    assert "a ReadWrite operation also writes" in out


def test_application_write_on_users_offers_administrative_unit():
    _, out = run("PATCH /users/{id}")
    assert "administrative unit scope" in out


def test_bad_calls_fail():
    code, out = run("--file", str(REFS / "bad-calls.txt"))
    assert code == 1
    assert "FAIL GET /useres/{id}/manager: no published path matches" in out
    assert "Do not treat this as needing no permission" in out
    assert "FAIL PATCH /users/{id}/manager: the path is published for DELETE, GET, PUT, not PATCH" in out
    assert "key syntax users('someone@example.com') read as users/{id}" in out
    assert "matched a published path" not in out.splitlines()[-1]


def test_me_has_no_application_permission():
    code, out = run("GET /me/events")
    assert code == 0
    assert "Application" not in rows(out, "GET /me/events")
    assert "Application permissions aren't supported when using the `/me` endpoint" in out


def test_least_without_a_published_level_is_a_check():
    _, out = run("GET /users/{id}/events")
    assert "publishes no privilege level" in out
    assert "one least privileged permission per scheme" not in out.splitlines()[-1]


def test_url_and_path_addressing():
    code, out = run("GET https://graph.microsoft.com/v1.0/me/drive/root:/a/b.xlsx:/content?x=1")
    assert code == 0, out
    assert "path-based addressing read as {id}" in out
    assert "query string left out" in out


def test_find_path():
    code, out = run("--find-path", "users", "manager")
    assert code == 0
    assert "/users/{id}/manager" in out


def test_json_output(tmp_path):
    target = tmp_path / "calls.json"
    code, _ = run("GET /users/{id}/manager", "--json", str(target))
    assert code == 0
    data = json.loads(target.read_text())
    scheme = data["calls"][0]["schemes"]["A"]
    assert scheme["least"] == "User.Read.All"
    assert data["source"]["commit"]


def test_unreadable_data_exits_2(tmp_path):
    code, out = run("GET /users", "--data", str(tmp_path / "missing.json"))
    assert code == 2


def test_data_records_its_source():
    data = json.loads((REFS / "graph-paths.json").read_text())
    for key in ("repository", "commit", "licence", "read", "sha256"):
        assert data["source"][key]
    assert (REFS / "LICENSE-graph-data.txt").read_text().startswith("MIT License")
    narrower = json.loads((REFS / "narrower.json").read_text())
    assert "Sites.Selected" in narrower["sharepoint_selected_scopes"]
    assert narrower["me_endpoint"]["sentence"]
