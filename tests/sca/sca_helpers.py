"""Helpers for the Security Copilot tooling tests (named so they never clash with other test helpers)."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "repo"
AGENT = "fixture-triage"

if str(REPO / "tools") not in sys.path:
    sys.path.insert(0, str(REPO / "tools"))


def load_profile(root: Path, name: str) -> dict:
    profile = yaml.safe_load((root / "profiles" / f"{name}.yaml").read_text(encoding="utf-8"))
    profile["id"] = name
    return profile


def agent_dir(root: Path) -> Path:
    return root / "security-copilot" / "agents" / AGENT


def read_agent(root: Path) -> dict:
    return yaml.safe_load((agent_dir(root) / "agent.yaml").read_text(encoding="utf-8"))


def write_agent(root: Path, data: dict) -> None:
    (agent_dir(root) / "agent.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def edit_file(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def skill(manifest: dict, name: str) -> dict:
    for group in manifest["SkillGroups"]:
        for s in group.get("Skills") or []:
            if s["Name"] == name:
                return s
    raise KeyError(name)


def has_skill(manifest: dict, name: str) -> bool:
    try:
        skill(manifest, name)
    except KeyError:
        return False
    return True
