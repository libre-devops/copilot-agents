"""tools/package.py: the dist/<profile>/ layout, deterministic zips, SHA256SUMS, nothing extra."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

import common
from helpers import add_skill, attach_skill, make_basic, remove_sca, run, write


def build(repo: Path, profile: str = "default") -> None:
    rendered = run(repo, "render.py", "--profile", profile, "--platform", "m365")
    assert rendered.returncode == 0, rendered.stderr
    packaged = run(repo, "package.py", "--profile", profile, "--platform", "m365")
    assert packaged.returncode == 0, packaged.stderr


def test_layout_and_checksums(repo: Path) -> None:
    build(repo)
    dist = repo / "dist" / "default"
    premium = repo / "m365" / "premium" / "agents"
    agents = sorted(p.name for p in premium.iterdir() if (p / "agent.yaml").is_file())
    zips = sorted(p.name for p in (dist / "m365" / "premium").glob("*.zip"))
    assert zips == [f"{a}-1.0.0.zip" for a in agents]

    sums = (dist / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    listed = {}
    for line in sums:
        digest, name = line.split("  ", 1)
        listed[name] = digest
    files = {
        p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file() and p.name != "SHA256SUMS"
    }
    assert set(listed) == files
    for name, digest in listed.items():
        assert hashlib.sha256((dist / name).read_bytes()).hexdigest() == digest


def test_app_package_holds_only_what_the_manifests_reference(repo: Path) -> None:
    build(repo)
    with zipfile.ZipFile(repo / "dist" / "default" / "m365" / "premium" / "logic-app-author-1.0.0.zip") as z:
        names = sorted(z.namelist())
        assert [n for n in names if not n.startswith("skills/")] == [
            "color.png", "declarativeAgent.json", "manifest.json", "outline.png"
        ]
        da = json.loads(z.read("declarativeAgent.json"))
        app = json.loads(z.read("manifest.json"))
    folders = {s["folder"].removeprefix("./") + "/" for s in da.get("agent_skills", [])}
    assert all(any(n.startswith(f) for f in folders) for n in names if n.startswith("skills/"))
    assert all(f + "SKILL.md" in names for f in folders)
    assert common.schema_errors(common.SCHEMA_FILES[("declarative-agent", "v1.9")], da) == []
    assert common.schema_errors(common.SCHEMA_FILES[("app-manifest", "1.31")], app) == []


def test_zips_are_deterministic(repo: Path) -> None:
    build(repo)
    first = (repo / "dist" / "default" / "SHA256SUMS").read_bytes()
    packaged = run(repo, "package.py", "--platform", "m365")
    assert packaged.returncode == 0, packaged.stderr
    assert (repo / "dist" / "default" / "SHA256SUMS").read_bytes() == first


def test_skill_zip_has_skill_md_at_its_root(repo: Path) -> None:
    add_skill(repo, "check-thing", version="2.3")
    attach_skill(repo, "terraform-author", "check-thing")
    build(repo)
    skill_zip = repo / "dist" / "default" / "m365" / "skills" / "check-thing-2.3.zip"
    with zipfile.ZipFile(skill_zip) as z:
        names = sorted(z.namelist())
    assert names == ["SKILL.md", "references/notes.md", "references/sources.md", "scripts/check.py"]

    with zipfile.ZipFile(repo / "dist" / "default" / "m365" / "premium" / "terraform-author-1.0.0.zip") as z:
        names = set(z.namelist())
    assert "skills/check-thing/SKILL.md" in names
    assert not any("/tests/" in n for n in names)


def test_an_extra_file_is_refused(repo: Path) -> None:
    assert run(repo, "render.py", "--platform", "m365").returncode == 0
    write(repo / "rendered" / "m365" / "premium" / "terraform-author" / "notes.txt", "stray\n")
    result = run(repo, "package.py", "--platform", "m365")
    assert result.returncode == 1
    assert "notes.txt" in result.stderr


def test_nothing_rendered_says_so(repo: Path) -> None:
    result = run(repo, "package.py", "--profile", "example", "--platform", "m365")
    assert result.returncode == 2
    assert "just render example" in result.stderr


def test_other_profiles_package_into_their_own_folder(repo: Path) -> None:
    build(repo, "example")
    assert sorted((repo / "dist" / "example" / "m365" / "premium").glob("*.zip"))
    assert not (repo / "dist" / "default").exists()


def test_without_security_copilot_tooling_it_says_so(repo: Path) -> None:
    remove_sca(repo)
    assert run(repo, "render.py").returncode == 0
    result = run(repo, "package.py")
    assert result.returncode == 0, result.stderr
    assert common.SCA_MISSING in result.stdout


def test_release_notes_need_a_dated_matching_section(repo: Path) -> None:
    # The scratch copy's section for its pyproject version, whatever its date, made Unreleased and
    # then dated.
    pyproject = (repo / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE).group(1)
    changelog = repo / "CHANGELOG.md"
    released = changelog.read_text(encoding="utf-8")
    heading = re.compile(rf"^## \[{re.escape(version)}\] - .*$", re.MULTILINE)
    assert heading.search(released), f"CHANGELOG.md has a {version} section"
    changelog.write_text(heading.sub(f"## [{version}] - Unreleased", released, count=1), encoding="utf-8")
    unreleased = run(repo, "release_notes.py", version)
    assert unreleased.returncode == 1
    assert "Unreleased" in unreleased.stderr

    changelog.write_text(heading.sub(f"## [{version}] - 2027-01-15", released, count=1), encoding="utf-8")
    dated = run(repo, "release_notes.py", f"v{version}")
    assert dated.returncode == 0, dated.stderr
    assert "### Verified offline" in dated.stdout and "### Not verified" in dated.stdout
    assert "## [0.4.1]" not in dated.stdout

    wrong = run(repo, "release_notes.py", "0.4.1")
    assert wrong.returncode == 1
    assert "pyproject.toml" in wrong.stderr


def test_packages_are_split_by_edition(repo: Path) -> None:
    agent = make_basic(repo)
    assert run(repo, "render.py", "--platform", "m365").returncode == 0
    packaged = run(repo, "package.py", "--platform", "m365")
    assert packaged.returncode == 0, packaged.stderr
    m365 = repo / "dist" / "default" / "m365"
    assert (m365 / "basic" / f"{agent}-1.0.0.zip").is_file()
    assert (m365 / "premium" / "powershell-author-1.0.0.zip").is_file()
    assert not list(m365.glob("*.zip")), "no package outside an edition folder"
    sums = (repo / "dist" / "default" / "SHA256SUMS").read_text(encoding="utf-8")
    assert f"m365/basic/{agent}-1.0.0.zip" in sums
