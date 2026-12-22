"""Promptbooks: source rules, the paste guide, and their place in render, lint and package."""

from __future__ import annotations

import pytest
import sca
import yaml
from sca.linting import GUARDRAIL
from sca.promptbooks import promptbook_ids
from sca_helpers import AGENT, REPO, agent_dir

BOOK = {
    "version": "1.2.0",
    "name": "{{profile.security_copilot.publisher}} account check",
    "description": "Checks one account.",
    "tags": ["identity", "triage"],
    "plugins": ["Microsoft Entra"],
    "inputs": [{"name": "USER_UPN", "description": "The account.", "example": "ash@example.com"}],
    "prompts": [
        {"prompt": f"Describe <USER_UPN>. {GUARDRAIL}"},
        {"prompt": "Look up its addresses.", "continue_on_failure": True},
    ],
}


def write_book(root, book_id="account-check", **changes):
    path = root / "security-copilot" / "promptbooks" / f"{book_id}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({**BOOK, **changes}, sort_keys=False), encoding="utf-8")
    return path


def render(profile, root, **kwargs):
    out = sca.output_dir(profile["id"], root)
    return out, sca.render(profile, root, out, **kwargs)


def test_guide_carries_every_value_in_blocks_that_copy_whole(repo, profile):
    write_book(repo)
    out, entries = render(profile, repo)
    text = (out / "promptbooks" / "account-check.md").read_text(encoding="utf-8")
    name = f"{profile['security_copilot']['publisher']} account check"
    assert f"## Name\n\n```text\n{name}\n```\n" in text
    assert "```text\nidentity\ntriage\n```" in text
    assert f"### Prompt 1\n\n```text\nDescribe <USER_UPN>. {GUARDRAIL}\n```\n" in text
    assert "### Prompt 2 (continue on failure)" in text
    assert "(the pencil icon) for prompt 2." in text
    assert "| `<USER_UPN>` | The account. | ash@example.com |" in text
    (entry,) = [e for e in entries if e.get("kind") == "promptbook"]
    assert (entry["id"], entry["version"], entry["prompts"]) == ("account-check", "1.2.0", 2)


def test_a_promptbook_without_inputs_or_optional_steps_says_nothing_about_them(repo, profile):
    write_book(repo, inputs=[], prompts=[{"prompt": f"List open incidents. {GUARDRAIL}"}])
    out, _ = render(profile, repo)
    text = (out / "promptbooks" / "account-check.md").read_text(encoding="utf-8")
    assert "Inputs" not in text and "Continue on failure" not in text and "angle brackets" not in text
    assert "6. Choose **Just me**" in text


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"prompts": [{"prompt": f"Describe <USER_UPN> on <DEVICE>. {GUARDRAIL}"}]}, "<DEVICE> is not a"),
        ({"prompts": [{"prompt": f"Describe <user upn>. {GUARDRAIL}"}]}, "<user upn> is not a"),
        ({"prompts": [{"prompt": f"Describe it. {GUARDRAIL}"}]}, "no prompt uses input USER_UPN"),
        ({"inputs": BOOK["inputs"] * 2}, "input USER_UPN is declared twice"),
        ({"prompts": [{"prompt": "Describe <USER_UPN>."}]}, "lacks the injection guardrail"),
        ({"name": "{{profile.tokens.nope}}"}, "no value for profile.tokens.nope"),
        ({"description": "Reads {{dataset:alerts}}."}, "unresolved placeholder"),
        ({"description": "One \u2014 two."}, "em dash"),
        ({"version": "1.0"}, "schema: version"),
        ({"owner": "someone"}, "schema: <root>"),
    ],
)
def test_a_source_that_cannot_ship_is_an_error(repo, profile, changes, message):
    write_book(repo, **changes)
    with pytest.raises(sca.ScaError) as exc:
        render(profile, repo)
    assert message in str(exc.value)
    errors, _ = sca.lint(profile, repo, sca.output_dir("default", repo))
    assert any(message in e for e in errors)


def test_a_broken_promptbook_leaves_the_last_render_as_it_was(repo, profile):
    write_book(repo)
    out, _ = render(profile, repo)
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    write_book(repo, prompts=[{"prompt": "no guardrail"}])
    with pytest.raises(sca.ScaError):
        render(profile, repo)
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_two_promptbooks_cannot_share_a_name(repo, profile):
    write_book(repo)
    write_book(repo, "second")
    with pytest.raises(sca.ScaError, match="two promptbooks are named"):
        render(profile, repo)


def test_lint_finds_missing_stale_and_left_over_guides(repo, profile):
    source = write_book(repo)
    out, _ = render(profile, repo)
    assert sca.lint(profile, repo, out) == ([], [])

    guide = out / "promptbooks" / "account-check.md"
    guide.write_text("edited\n", encoding="utf-8")
    assert "differs from a fresh render" in "\n".join(sca.lint(profile, repo, out)[0])
    guide.unlink()
    assert "missing; render profile default first" in "\n".join(sca.lint(profile, repo, out)[0])

    render(profile, repo)
    source.unlink()
    assert "no promptbook source" in "\n".join(sca.lint(profile, repo, out)[0])
    render(profile, repo)
    assert not (out / "promptbooks").exists()


def test_one_agent_or_test_mode_leaves_promptbooks_alone(repo, profile):
    write_book(repo)
    out, _ = render(profile, repo)
    guide = out / "promptbooks" / "account-check.md"
    guide.write_text("kept\n", encoding="utf-8")
    _, entries = render(profile, repo, agents=[AGENT])
    assert guide.read_text(encoding="utf-8") == "kept\n" and len(entries) == 1
    test_out = sca.test_dir("default", repo)
    assert all(e.get("kind") != "promptbook" for e in sca.render(profile, repo, test_out, test_mode=True))
    assert not (test_out / "promptbooks").exists()


def test_package_writes_the_guide_by_version_and_refuses_a_stale_one(repo, profile):
    write_book(repo)
    out, _ = render(profile, repo)
    dist = repo / "dist" / "default"
    paths = sca.package(profile, repo, out, dist)
    target = dist / "security-copilot" / "promptbooks" / "account-check-1.2.0.md"
    assert paths[-1] == target
    assert target.read_bytes() == (out / "promptbooks" / "account-check.md").read_bytes()
    write_book(repo, version="1.3.0")
    with pytest.raises(sca.ScaError, match="render profile default again"):
        sca.package(profile, repo, out, dist)


def test_promptbooks_is_not_an_agent_id(repo, profile):
    agent_dir(repo).rename(agent_dir(repo).with_name("promptbooks"))
    with pytest.raises(sca.ScaError, match="kept for promptbooks"):
        render(profile, repo)


def test_the_shipped_promptbooks_are_read_only_and_brand_free():
    ids = promptbook_ids(REPO)
    assert ids
    for book_id in ids:
        path = REPO / "security-copilot" / "promptbooks" / f"{book_id}.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert data["name"].startswith("{{profile.tokens.brand_short}} "), book_id
        last = data["prompts"][-1]["prompt"]
        assert "for a person to approve" in last and "Do not say that any action was taken." in last, book_id
        assert "not assessed" in data["prompts"][0]["prompt"], book_id
