"""Vendored knowledge: every committed file carries a licence, frozen copies stay as fetched and
ship in every profile, and sources whose licence is not confirmed stay in the gitignored local/."""

from __future__ import annotations

import subprocess
from pathlib import Path

import fetch_knowledge as fk
import pytest
import yaml

import common
from helpers import REPO, agent_yaml, run

SOURCES = yaml.safe_load(fk.SOURCES.read_text(encoding="utf-8"))["sources"]
REVIEWER = "mde-exclusion-reviewer"
FROZEN = "mde-exclusions-to-avoid.txt"


def committed_knowledge() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "m365/knowledge"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout
    return [Path(line).name for line in out.splitlines() if Path(line).parent.name == "knowledge"
            and line.endswith(".txt")]


def test_every_source_names_a_licence() -> None:
    for source in SOURCES:
        assert source.get("licence"), source["name"]
        if source["licence"] != common.UNCONFIRMED_LICENCE:
            assert source["licence_url"].startswith("https://"), source["name"]
            assert source["copyright"], source["name"]


def test_no_unconfirmed_source_is_committed() -> None:
    unconfirmed = {s["name"] for s in SOURCES if s["licence"] == common.UNCONFIRMED_LICENCE}
    assert not unconfirmed & set(committed_knowledge())


def test_every_committed_file_has_a_source_and_carries_its_notice() -> None:
    by_name = {s["name"]: s for s in SOURCES}
    for name in committed_knowledge():
        assert name in by_name, f"{name} has no sources.yaml entry"
        text = (fk.KNOWLEDGE / name).read_text(encoding="utf-8")
        assert text.startswith(fk.header(by_name[name])), name


def test_attribution_file_is_current() -> None:
    assert fk.ATTRIBUTION.read_text(encoding="utf-8") == fk.attribution(SOURCES)


def test_frozen_copies_name_their_archive_and_current_page() -> None:
    frozen = [s for s in SOURCES if s.get("frozen")]
    assert frozen
    for source in frozen:
        assert source["archive"].startswith("https://archive.softwareheritage.org/"), source["name"]
        assert source["current"].startswith("https://learn.microsoft.com/"), source["name"]
        assert f"Current page, for reference only: {source['current']}" in fk.header(source)


def test_reheader_keeps_the_frozen_body_exactly() -> None:
    source = next(s for s in SOURCES if s["name"] == FROZEN)
    text = (fk.KNOWLEDGE / FROZEN).read_text(encoding="utf-8")
    assert fk.reheader(source) == text
    body = text[text.index(f"# {source['title']}\n"):]
    assert fk.reheader(source).endswith(body)


def test_notice_file_travels_in_the_header_verbatim() -> None:
    source = next(s for s in SOURCES if s.get("notice_file"))
    notice = (fk.KNOWLEDGE / source["notice_file"]).read_text(encoding="utf-8").rstrip("\n")
    assert notice in fk.header(source)


def test_mpl_sources_carry_the_mpl_notice() -> None:
    source = next(s for s in SOURCES if s["licence"] == "MPL-2.0")
    assert "Mozilla Public License, v. 2.0" in fk.header(source)


def test_current_pages_are_never_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    current = {s["current"] for s in SOURCES if s.get("current")}
    fetched: list[str] = []
    monkeypatch.setattr(fk, "fetch", lambda url, learn=False: fetched.append(url) or "# x\n")
    monkeypatch.setattr(fk, "write", lambda target, content: None)
    monkeypatch.setattr("sys.argv", ["fetch_knowledge.py"])
    assert fk.main() == 0
    assert fetched and not current & set(fetched)
    assert not {s["url"] for s in SOURCES if s.get("frozen")} & set(fetched)


def test_unconfirmed_sources_go_to_local_with_a_warning() -> None:
    source = {"name": "x.txt", "url": "https://learn.microsoft.com/x", "licence": common.UNCONFIRMED_LICENCE}
    assert fk.target_for(source) == fk.LOCAL / "x.txt"
    assert "never commit or publish" in fk.header(source)


def test_learn_pages_keep_placeholders(monkeypatch: pytest.MonkeyPatch) -> None:
    page = "---\ntitle: x\n---\n\n# Page\n\nDo not exclude `C:\\Users\\<UserProfileName>\\AppData`.\n"
    monkeypatch.setattr(fk, "fetch", lambda url, learn=False: page)
    source = {"name": "x.txt", "url": "https://learn.microsoft.com/x", "title": "X", "format": "learn",
              "licence": common.UNCONFIRMED_LICENCE}
    text = fk.build(source)
    assert "<UserProfileName>" in text and "title: x" not in text


def test_a_source_without_a_licence_is_refused(repo: Path) -> None:
    path = repo / "m365" / "knowledge" / "sources.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    del data["sources"][0]["licence"]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    result = run(repo, "fetch_knowledge.py", "--check")
    assert result.returncode == 2
    assert "no licence declared" in result.stderr


# ------------------------------------------------------------------------------------------ render

def pack(root: Path, profile: str) -> Path:
    base = root / "rendered" if profile == "default" else root / "build" / profile
    return base / "m365" / "premium" / REVIEWER


def test_every_profile_ships_the_frozen_copy_even_with_a_local_one(repo: Path) -> None:
    local = repo / "m365" / "knowledge" / "local"
    local.mkdir(parents=True)
    (local / FROZEN).write_text("Current Learn page.\n", encoding="utf-8")
    frozen = (repo / "m365" / "knowledge" / FROZEN).read_text(encoding="utf-8")

    for profile in ("default", "example"):
        assert run(repo, "render.py", "--profile", profile).returncode == 0
        assert (pack(repo, profile) / "knowledge" / FROZEN).read_text(encoding="utf-8") == frozen


def add_unconfirmed_source(root: Path, name: str) -> None:
    path = root / "m365" / "knowledge" / "sources.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["sources"].append({"name": name, "title": "Org only", "url": "https://learn.microsoft.com/x",
                            "format": "learn", "licence": common.UNCONFIRMED_LICENCE})
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    spec = agent_yaml(root, REVIEWER)
    text = spec.read_text(encoding="utf-8")
    spec.write_text(text.replace("\nknowledge_files:\n", f"\nknowledge_files:\n  - {name}\n", 1),
                    encoding="utf-8")


def test_an_unconfirmed_source_is_held_back_until_fetched_locally(repo: Path) -> None:
    add_unconfirmed_source(repo, "org-only.txt")

    for profile in ("default", "example"):
        result = run(repo, "render.py", "--profile", profile)
        assert result.returncode == 0, result.stderr
        guide = (pack(repo, profile) / "BUILD-GUIDE.md").read_text(encoding="utf-8")
        assert "Not shipped: fetch these for your own use" in guide
        assert "- `org-only.txt`" in guide
        assert not (pack(repo, profile) / "knowledge" / "org-only.txt").exists()

    local = repo / "m365" / "knowledge" / "local"
    local.mkdir(parents=True)
    (local / "org-only.txt").write_text("Fetched.\n", encoding="utf-8")
    assert run(repo, "render.py", "--profile", "example").returncode == 0
    assert (pack(repo, "example") / "knowledge" / "org-only.txt").is_file()
    assert run(repo, "render.py").returncode == 0
    assert not (pack(repo, "default") / "knowledge" / "org-only.txt").exists()
