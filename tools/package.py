#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6", "jsonschema>=4.21"]
# ///
"""Package a rendered profile into dist/<profile>/.

    dist/<profile>/m365/<edition>/<id>-<version>.zip       app package (admin upload or org catalog)
    dist/<profile>/m365/skills/<skill>-<version>.zip       Agent Builder skill upload, SKILL.md at root
    dist/<profile>/security-copilot/...                    from tools/sca/ (direct upload and Store zip)
    dist/<profile>/security-copilot/promptbooks/...        one paste guide per promptbook
    dist/<profile>/SHA256SUMS                              over every file above

Packages are built from the rendered tree (rendered/ for the default profile, build/<profile>/
otherwise), so run `just render` and `just lint` first; `just package` does all three. Zips are
deterministic: entries sorted, fixed timestamps and permissions, so the same source gives the same
bytes and the same SHA256SUMS.

Usage:
    uv run tools/package.py                    # default profile
    uv run tools/package.py --profile acme
    uv run tools/package.py --platform m365

Exit codes: 0 packaged, 1 a package broke a rule, 2 usage or nothing rendered.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

import common
import skills as skill_rules
from common import DEFAULT_PROFILE, M365_PLATFORM, ROOT, SC_PLATFORM, SKILLS

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
# The Agents Toolkit route limits the whole app package to 10 MB
# (https://learn.microsoft.com/en-us/plugins/declarative-agent-skills, read 20 December 2026).
MAX_APP_PACKAGE_BYTES = 10 * 1024 * 1024
# Rendered beside the manifests for a human, never packaged.
NOT_PACKAGED = {"BUILD-GUIDE.md", "knowledge"}


class PackageError(Exception):
    """A package would break a platform rule."""


def write_zip(target: Path, entries: list[tuple[str, Path]]) -> Path:
    """A deterministic zip: sorted entries, fixed timestamp and permissions."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, source in sorted(entries):
            info = zipfile.ZipInfo(arcname, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(info, source.read_bytes())
    return target


def app_package_entries(agent_dir: Path) -> list[tuple[str, Path]]:
    """What goes in an app package: the two manifests, the icons, listed skills, embedded files.

    Anything else in the rendered folder is refused rather than packaged: store validation wants no
    extra files, and a stray file is a validation failure waiting to happen.
    """
    da = json.loads((agent_dir / "declarativeAgent.json").read_text(encoding="utf-8"))
    app = json.loads((agent_dir / "manifest.json").read_text(encoding="utf-8"))
    allowed = {"manifest.json", "declarativeAgent.json", *app.get("icons", {}).values()}
    for cap in da.get("capabilities", []):
        if cap.get("name") == "EmbeddedKnowledge":
            allowed |= {f.get("file") for f in cap.get("files", [])}
    for action in da.get("actions", []) or []:
        if action.get("file"):
            allowed.add(str(action["file"]).removeprefix("./"))
    skill_roots = [
        str(s.get("folder", "")).removeprefix("./").rstrip("/") + "/" for s in da.get("agent_skills", [])
    ]

    entries = []
    for path in sorted(agent_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(agent_dir).as_posix()
        if name.split("/")[0] in NOT_PACKAGED:
            continue
        if any(part.startswith(".") for part in name.split("/")):
            raise PackageError(f"{agent_dir.name}: hidden file {name} must not be in a package")
        if name in allowed or any(name.startswith(root) for root in skill_roots):
            entries.append((name, path))
        else:
            raise PackageError(
                f"{agent_dir.name}: {name} is not referenced by the manifests and would be an extra "
                "file in the package"
            )
    missing = sorted(allowed - {name for name, _ in entries})
    if missing:
        raise PackageError(f"{agent_dir.name}: referenced but not rendered: {', '.join(missing)}")
    return entries


def package_m365(profile: dict, dist: Path) -> list[Path]:
    rendered = common.output_dir(profile["id"], M365_PLATFORM)
    # <rendered>/<edition>/<id>/, packaged into <dist>/m365/<edition>/.
    agents = sorted(
        agent
        for edition in common.EDITIONS
        if (rendered / edition).is_dir()
        for agent in (rendered / edition).iterdir()
        if (agent / "declarativeAgent.json").is_file()
    )
    if not agents:
        where = rendered.relative_to(ROOT)
        raise PackageError(f"nothing rendered in {where}, run `just render {profile['id']}` first")
    version = str(profile["package"]["version"])
    out = dist / M365_PLATFORM
    written: list[Path] = []
    used_skills: set[str] = set()
    for agent_dir in agents:
        entries = app_package_entries(agent_dir)
        edition = agent_dir.parent.name
        target = write_zip(out / edition / f"{agent_dir.name}-{version}.zip", entries)
        size = target.stat().st_size
        if size > MAX_APP_PACKAGE_BYTES:
            print(f"  WARN {target.name} is {size} bytes, over the 10 MB Agents Toolkit package limit")
        written.append(target)
        da = json.loads((agent_dir / "declarativeAgent.json").read_text(encoding="utf-8"))
        used_skills |= {Path(s["folder"]).name for s in da.get("agent_skills", [])}
        print(f"  packaged {target.relative_to(ROOT)}")

    # One Agent Builder zip per skill: SKILL.md at the zip root, no enclosing folder.
    for skill in sorted(used_skills):
        source = SKILLS / skill
        version_xy = skill_rules.skill_version(source)
        if version_xy is None:
            raise PackageError(f'skill {skill}: description must end "Skill version X.Y."')
        entries = [(rel.as_posix(), source / rel) for rel in skill_rules.packaged_files(source)]
        target = write_zip(out / "skills" / f"{skill}-{version_xy}.zip", entries)
        if target.stat().st_size > skill_rules.MAX_ZIP_BYTES:
            raise PackageError(f"{target.name} is over the 50 MB Agent Builder skill upload limit")
        written.append(target)
        print(f"  packaged {target.relative_to(ROOT)}")
    return written


def package_security_copilot(profile: dict, dist: Path) -> list[Path]:
    sca = common.load_sca()
    if sca is None:
        print(common.SCA_MISSING)
        return []
    rendered = common.output_dir(profile["id"], SC_PLATFORM)
    try:
        written = list(sca.package(profile, ROOT, rendered, dist / SC_PLATFORM))
    except getattr(sca, "ScaError", PackageError) as exc:
        raise PackageError(f"security-copilot: {exc}") from exc
    where = rendered.relative_to(ROOT)
    if not written:
        raise PackageError(f"nothing rendered in {where}, run `just render {profile['id']}` first")
    for path in written:
        print(f"  packaged {Path(path).resolve().relative_to(ROOT)}")
    print(f"  setup steps for each agent: {where}/<agent>/BUILD-GUIDE.md")
    return written


def write_checksums(dist: Path) -> Path:
    """SHA256SUMS over every file in dist/<profile>/, in `sha256sum -c` format."""
    target = dist / "SHA256SUMS"
    lines = []
    for path in sorted(p for p in dist.rglob("*") if p.is_file() and p != target):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(dist).as_posix()}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Package a rendered profile into dist/<profile>/.")
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument("--platform", choices=("all", *common.PLATFORMS), default="all")
    args = parser.parse_args()

    try:
        profile = common.load_profile(args.profile)
    except common.ProfileError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2

    # One platform replaces only its own folder: the other platform's packages stay, and SHA256SUMS
    # is written again over both.
    dist = common.dist_dir(profile["id"])
    stale = dist if args.platform == "all" else dist / args.platform
    if stale.is_dir():
        shutil.rmtree(stale)
    dist.mkdir(parents=True, exist_ok=True)
    print(f"Packaging profile {profile['id']} into {dist.relative_to(ROOT)}/:")
    try:
        if args.platform in ("all", M365_PLATFORM):
            package_m365(profile, dist)
        if args.platform in ("all", SC_PLATFORM):
            package_security_copilot(profile, dist)
    except PackageError as exc:
        print(f"\nERROR {exc}", file=sys.stderr)
        return 2 if "nothing rendered" in str(exc) else 1
    sums = write_checksums(dist)
    count = len(sums.read_text(encoding="utf-8").splitlines())
    print(f"  wrote {sums.relative_to(ROOT)} ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
