"""Package rendered Security Copilot manifests for the two upload routes.

- `<id>-<version>.yaml`: the manifest as rendered, for Sources, Custom, Upload plugin.
- `<id>-<version>-store.zip`: the Security Store layout, `PackageManifest.yaml` at the root and
  `<AgentName>/AgentManifest.yaml`, where AgentName is the AgentDefinition's Name.

Zips are reproducible: sorted entries, fixed timestamps and permissions, so SHA256SUMS only
changes when a manifest does.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import yaml

from . import yamlout
from .common import (
    AGENTS_DIR,
    MANIFEST_NAME,
    ScaError,
    agent_ids,
    platform_dir,
    read_yaml,
    rel,
    rendered_root,
)

ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def _entry(name: str, directory: bool = False) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
    info.create_system = 3
    if directory:
        info.external_attr = (0o40755 << 16) | 0x10
    else:
        info.external_attr = 0o100644 << 16
        info.compress_type = zipfile.ZIP_DEFLATED
    return info


def package_manifest(agent_name: str, description: str) -> str:
    """PackageManifest.yaml in the layout Microsoft's Security Store publishing guide shows."""
    body = {
        "manifest": [
            {"id": agent_name, "description": " ".join(description.split()), "type": "CopilotAgent"}
        ],
        "schema": {"version": "1.0.0"},
    }
    return yamlout.dump(body)


def store_zip(target: Path, agent_name: str, description: str, manifest_bytes: bytes) -> None:
    with zipfile.ZipFile(target, "w") as zf:
        zf.writestr(_entry("PackageManifest.yaml"), package_manifest(agent_name, description).encode("utf-8"))
        zf.writestr(_entry(f"{agent_name}/", directory=True), b"")
        zf.writestr(_entry(f"{agent_name}/{MANIFEST_NAME}"), manifest_bytes)


def package_agents(profile_id: str, root: Path, rendered_dir: Path, dist_dir: Path) -> list[Path]:
    root = Path(root)
    rendered = rendered_root(Path(rendered_dir))
    dest = platform_dir(Path(dist_dir))
    if dest.is_dir():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for agent_id in agent_ids(root):
        path = rendered / agent_id / MANIFEST_NAME
        if not path.is_file():
            # Not rendered for this profile (a dataset it needs is off), or not rendered yet.
            continue
        source = read_yaml(root / AGENTS_DIR / agent_id / "agent.yaml") or {}
        version = str(source.get("version", ""))
        if not version:
            raise ScaError(f"{AGENTS_DIR.as_posix()}/{agent_id}/agent.yaml: no version")
        data = path.read_bytes()
        manifest = yaml.safe_load(data) or {}
        definitions = manifest.get("AgentDefinitions") or []
        if len(definitions) != 1 or not definitions[0].get("Name"):
            raise ScaError(
                f"{rel(path, root)}: the Store package needs exactly one AgentDefinition with a Name"
            )
        agent_name = str(definitions[0]["Name"])
        description = str(
            definitions[0].get("Description") or (manifest.get("Descriptor") or {}).get("Description", "")
        )

        plain = dest / f"{agent_id}-{version}.yaml"
        plain.write_bytes(data)
        written.append(plain)

        store = dest / f"{agent_id}-{version}-store.zip"
        store_zip(store, agent_name, description, data)
        written.append(store)
    return written
