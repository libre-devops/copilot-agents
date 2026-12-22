"""Command line for the Security Copilot recipes in security-copilot.just.

    PYTHONPATH=tools uv run python -m sca render  --profile default [--test] [agent ...]
    PYTHONPATH=tools uv run python -m sca lint    --profile default
    PYTHONPATH=tools uv run python -m sca package --profile default
    PYTHONPATH=tools uv run python -m sca emulator --port 8080 --name copilot-agents-kusto
    PYTHONPATH=tools uv run python -m sca test    --profile default --ldo "uvx --from ... ldo"
    PYTHONPATH=tools uv run python -m sca sops

The sca-render, sca-lint and sca-package recipes do not come here: they run tools/render.py,
lint.py and package.py with `--platform security-copilot`, which also keep inventory.json and
SHA256SUMS in step. render, lint and package here work on any `--root`, which is what the tests use.

Exit codes: 0 clean, 1 errors or failed cases, 2 usage or setup.
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import lint, output_dir, package, render, test_dir
from .common import AGENTS_DIR, DATASET_TESTS_DIR, SOP_DIR, ScaError, agent_ids, load_profile
from .sops import lint_sops

IMAGE = "mcr.microsoft.com/azuredataexplorer/kustainer-linux:latest"


def _root(args) -> Path:
    return Path(args.root).resolve()


def cmd_render(args) -> int:
    root = _root(args)
    profile = load_profile(root, args.profile)
    out = test_dir(args.profile, root) if args.test else output_dir(args.profile, root)
    entries = render(profile, root, out, agents=args.agents or None, test_mode=args.test)
    mode = "test mode " if args.test else ""
    print(f"Rendered {mode}Security Copilot agents for profile {args.profile} into {out.relative_to(root)}:")
    for e in entries:
        if e["status"] == "skipped":
            print(f"  {e['id']}: skipped, {e['reason']}")
            continue
        if e.get("kind") == "promptbook":
            print(f"  {e['id']} {e['version']}: promptbook, {e['prompts']} prompts")
            continue
        extra = f", removed {', '.join(e['removed_skills'])}" if e["removed_skills"] else ""
        print(f"  {e['id']} {e['version']}: {len(e['files'])} files{extra}")
    return 0


def cmd_lint(args) -> int:
    root = _root(args)
    profile = load_profile(root, args.profile)
    errors, warnings = lint(profile, root, output_dir(args.profile, root))
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"{'FAIL' if errors else 'OK'}    {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


def cmd_package(args) -> int:
    root = _root(args)
    profile = load_profile(root, args.profile)
    paths = package(profile, root, output_dir(args.profile, root), root / "dist" / args.profile)
    for path in paths:
        print(f"  packaged {path.relative_to(root)}")
    return 0


def cmd_sops(args) -> int:
    root = _root(args)
    errors, warnings, summary = lint_sops(root / SOP_DIR)
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if not errors:
        print(
            f"OK    {summary['files']} SOPs, {summary.get('ids', 0)} ids, {summary['characters']} characters"
        )
    return 1 if errors else 0


def _engine_up(engine: str) -> bool:
    body = json.dumps({"db": "NetDefaultDB", "csl": ".show version"}).encode()
    request = urllib.request.Request(
        f"{engine}/v1/rest/mgmt", data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def cmd_emulator(args) -> int:
    engine = f"http://127.0.0.1:{args.port}"
    if _engine_up(engine):
        print(f"Kusto emulator already answering at {engine}")
        return 0
    runtime = args.runtime or shutil.which("podman") or shutil.which("docker")
    if not runtime:
        print(
            "ERROR neither podman nor docker is installed; start the Kusto emulator yourself", file=sys.stderr
        )
        return 2
    exists = (
        subprocess.run(
            [runtime, "container", "inspect", args.name], capture_output=True, text=True, check=False
        ).returncode
        == 0
    )
    if exists:
        subprocess.run([runtime, "start", args.name], check=True, capture_output=True)
        print(f"Started existing container {args.name}")
    else:
        subprocess.run(
            [
                runtime,
                "run",
                "-d",
                "--name",
                args.name,
                "-e",
                "ACCEPT_EULA=Y",
                "-p",
                f"127.0.0.1:{args.port}:8080",
                IMAGE,
            ],
            check=True,
            capture_output=True,
        )
        print(f"Started {args.name} from {IMAGE} on {engine}")
    deadline = time.monotonic() + args.wait
    while time.monotonic() < deadline:
        if _engine_up(engine):
            print(f"Kusto emulator answering at {engine}")
            return 0
        time.sleep(3)
    print(f"ERROR the Kusto emulator did not answer at {engine} within {args.wait} s", file=sys.stderr)
    return 2


def plan_runs(root: Path, profile_id: str) -> list[dict]:
    """The `ldo copilot test` runs for one profile's test-mode render: one per agent and one for the
    dataset adapters. Only queries that have a case file are passed."""
    base = test_dir(profile_id, root)
    runs = []
    for agent_id in agent_ids(root):
        folder = base / agent_id
        tests = root / AGENTS_DIR / agent_id / "tests"
        if not folder.is_dir():
            continue
        queries = sorted(p for p in folder.glob("*.kql") if (tests / f"{p.stem}.yaml").is_file())
        untested = sorted(p.stem for p in folder.glob("*.kql") if not (tests / f"{p.stem}.yaml").is_file())
        runs.append(
            {
                "name": agent_id,
                "queries": queries,
                "tests": tests,
                "tables": folder / "tables.json",
                "untested": untested,
            }
        )
    folder = base / "datasets"
    if folder.is_dir():
        tests = root / DATASET_TESTS_DIR
        queries = sorted(p for p in folder.glob("*.kql") if (tests / f"{p.stem}.yaml").is_file())
        untested = sorted(p.stem for p in folder.glob("*.kql") if not (tests / f"{p.stem}.yaml").is_file())
        runs.append(
            {
                "name": "datasets",
                "queries": queries,
                "tests": tests,
                "tables": folder / "tables.json",
                "untested": untested,
            }
        )
    return runs


def cmd_test(args) -> int:
    root = _root(args)
    ldo = shlex.split(args.ldo)
    failed = 0
    for run in plan_runs(root, args.profile):
        for stem in run["untested"]:
            print(f"WARN  {run['name']}: {stem} has no cases")
        if not run["queries"]:
            continue
        command = [
            *ldo,
            "copilot",
            "test",
            *[str(q.relative_to(root)) for q in run["queries"]],
            "--tests",
            str(run["tests"].relative_to(root)),
            "--tables",
            str(run["tables"].relative_to(root)),
        ]
        if args.engine:
            command += ["--engine", args.engine]
        print(f"$ {shlex.join(command)}", flush=True)
        result = subprocess.run(command, cwd=root, check=False)
        if result.returncode != 0:
            failed += 1
    if failed:
        print(f"FAIL  {failed} test run(s) failed")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sca", description="Security Copilot tooling.")
    parser.add_argument("--root", default=".", help="repository root (default: current folder)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("render", help="render agents for a profile")
    p.add_argument("--profile", default="default")
    p.add_argument("--test", action="store_true", help="test mode: KQL files and tables for the emulator")
    p.add_argument("agents", nargs="*")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("lint", help="repo rules for agents, datasets, tests and SOPs")
    p.add_argument("--profile", default="default")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("package", help="direct upload YAML and Security Store zip per agent")
    p.add_argument("--profile", default="default")
    p.set_defaults(func=cmd_package)

    p = sub.add_parser("sops", help="lint the SOP library")
    p.set_defaults(func=cmd_sops)

    p = sub.add_parser("emulator", help="start the Kusto emulator, or reuse one already answering")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--name", default="copilot-agents-kusto")
    p.add_argument("--runtime", help="podman or docker (default: whichever is installed)")
    p.add_argument("--wait", type=int, default=180, help="seconds to wait for the engine")
    p.set_defaults(func=cmd_emulator)

    p = sub.add_parser("test", help="run ldo copilot test on a test-mode render")
    p.add_argument("--profile", default="default")
    p.add_argument("--ldo", default="uvx --from libre-devops-helpers==0.17.0 ldo")
    p.add_argument("--engine", help="Kusto emulator URL, for example http://127.0.0.1:8080")
    p.set_defaults(func=cmd_test)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ScaError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print(
            f"ERROR {shlex.join(exc.cmd)} failed: {(exc.stderr or b'').decode(errors='replace').strip()}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
