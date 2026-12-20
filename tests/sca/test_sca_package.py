"""Package: direct upload YAML and the Security Store zip layout."""

from __future__ import annotations

import zipfile

import pytest
import sca
import yaml
from sca_helpers import AGENT, read_agent, write_agent


def build(profile, root):
    out = sca.output_dir(profile["id"], root)
    sca.render(profile, root, out)
    return out, sca.package(profile, root, out, root / "dist" / profile["id"])


def test_both_files_per_agent_named_by_version(repo, profile):
    _, paths = build(profile, repo)
    dest = repo / "dist" / "default" / "security-copilot"
    assert paths == [dest / f"{AGENT}-1.2.0.yaml", dest / f"{AGENT}-1.2.0-store.zip"]


def test_direct_upload_file_is_the_rendered_manifest(repo, profile):
    out, paths = build(profile, repo)
    assert paths[0].read_bytes() == (out / AGENT / "AgentManifest.yaml").read_bytes()


def test_store_zip_layout(repo, profile):
    out, paths = build(profile, repo)
    with zipfile.ZipFile(paths[1]) as zf:
        assert zf.namelist() == [
            "PackageManifest.yaml",
            "FixtureTriageAgent/",
            "FixtureTriageAgent/AgentManifest.yaml",
        ]
        package = yaml.safe_load(zf.read("PackageManifest.yaml"))
        assert package == {
            "manifest": [
                {
                    "id": "FixtureTriageAgent",
                    "description": "Triages open alerts from the fixture datasets, one alert per run.",
                    "type": "CopilotAgent",
                }
            ],
            "schema": {"version": "1.0.0"},
        }
        assert (
            zf.read("FixtureTriageAgent/AgentManifest.yaml")
            == (out / AGENT / "AgentManifest.yaml").read_bytes()
        )
        assert all(not name.startswith(".") and "__MACOSX" not in name for name in zf.namelist())


def test_zip_is_reproducible(repo, profile):
    _, paths = build(profile, repo)
    first = paths[1].read_bytes()
    _, paths = build(profile, repo)
    assert paths[1].read_bytes() == first


def test_version_comes_from_the_source_and_old_files_go(repo, profile):
    build(profile, repo)
    data = read_agent(repo)
    data["version"] = "1.3.0"
    write_agent(repo, data)
    _, paths = build(profile, repo)
    dest = repo / "dist" / "default" / "security-copilot"
    assert sorted(p.name for p in dest.iterdir()) == [f"{AGENT}-1.3.0-store.zip", f"{AGENT}-1.3.0.yaml"]
    assert len(paths) == 2


def test_dist_dir_may_be_the_security_copilot_folder(repo, profile):
    out = sca.output_dir("default", repo)
    sca.render(profile, repo, out)
    target = repo / "dist" / "default" / "security-copilot"
    paths = sca.package(profile, repo, out, target)
    assert all(p.parent == target for p in paths)


def test_agents_not_rendered_are_not_packaged(repo, profile):
    profile["datasets"] = {"alerts": None}
    _, paths = build(profile, repo)
    assert paths == []


def test_package_needs_one_agent_definition(repo, profile):
    out = sca.output_dir("default", repo)
    sca.render(profile, repo, out)
    path = out / AGENT / "AgentManifest.yaml"
    manifest = yaml.safe_load(path.read_text())
    manifest["AgentDefinitions"] = []
    path.write_text(yaml.safe_dump(manifest))
    with pytest.raises(sca.ScaError, match="exactly one AgentDefinition"):
        sca.package(profile, repo, out, repo / "dist" / "default")
