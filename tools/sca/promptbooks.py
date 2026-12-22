"""Promptbooks: `security-copilot/promptbooks/<id>.yaml` into a paste guide.

The portal has no import for a promptbook: one is made from the prompts of a session, then edited in
a form (docs/platform-notes.md). So the source is ours, validated against
schema/promptbook.schema.json, and the output is `promptbooks/<id>.md`: each value in form order,
in a block that copies whole.

`{{profile.<dotted path>}}` works in every string. An input is written `<NAME>` in a prompt, the
portal's own syntax: angle brackets, no spaces.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .common import (
    DASHES,
    PLATFORM,
    PROMPTBOOK_SCHEMA,
    PROMPTBOOKS_DIR,
    PROMPTBOOKS_OUT,
    ScaError,
    platform_dir,
    read_yaml,
    rel,
    rendered_root,
    substitute_profile,
)
from .linting import GUARDRAIL, _schema_errors, _validator
from .rendering import iter_strings, map_strings

LEARN = "https://learn.microsoft.com/en-us/copilot/security"
INPUT_RE = re.compile(r"<([^<>\n]+)>")


@dataclass
class Promptbook:
    id: str
    version: str
    name: str
    description: str
    tags: list[str]
    plugins: list[str]
    inputs: list[dict]
    prompts: list[dict]
    text: str = field(default="", repr=False)  # the rendered guide

    @property
    def filename(self) -> str:
        return f"{self.id}.md"


def promptbook_ids(root: Path) -> list[str]:
    base = Path(root) / PROMPTBOOKS_DIR
    return sorted(p.stem for p in base.glob("*.yaml")) if base.is_dir() else []


def build_promptbook(book_id: str, root: Path, view: dict) -> Promptbook:
    """Render one promptbook in memory. Raises ScaError on anything that cannot ship."""
    where = f"{PROMPTBOOKS_DIR.as_posix()}/{book_id}.yaml"
    raw = read_yaml(root / PROMPTBOOKS_DIR / f"{book_id}.yaml")
    problems = _schema_errors(_validator(root, PROMPTBOOK_SCHEMA), raw, where)
    if problems:
        raise ScaError("; ".join(problems))

    data: dict[str, Any] = map_strings(raw, lambda s: str(substitute_profile(s, view, where)).strip())
    for text in iter_strings(data):
        if "{{" in text:
            raise ScaError(
                f"{where}: unresolved placeholder in {text[:60]!r}; a promptbook takes only "
                "{{profile.<path>}}, and an input is written <NAME>"
            )
        for dash, label in DASHES.items():
            if dash in text:
                raise ScaError(f"{where}: an {label} in {text[:60]!r}")

    inputs = data.get("inputs") or []
    declared = [i["name"] for i in inputs]
    twice = sorted({n for n in declared if declared.count(n) > 1})
    if twice:
        raise ScaError(f"{where}: input {', '.join(twice)} is declared twice")
    used = {n for p in data["prompts"] for n in INPUT_RE.findall(p["prompt"])}
    undeclared = sorted(used - set(declared))
    if undeclared:
        raise ScaError(
            f"{where}: {', '.join(f'<{n}>' for n in undeclared)} is not a declared input. The portal reads "
            "text in angle brackets as an input, so declare it under inputs or reword"
        )
    unused = [n for n in declared if n not in used]
    if unused:
        raise ScaError(f"{where}: no prompt uses input {', '.join(unused)}, so the portal never asks for it")
    # The prompts run in order and build on each other, so the rule comes before any retrieved data.
    if GUARDRAIL not in " ".join(data["prompts"][0]["prompt"].split()):
        raise ScaError(f"{where}: the first prompt lacks the injection guardrail: {GUARDRAIL!r}")

    book = Promptbook(
        id=book_id,
        version=str(data["version"]),
        name=data["name"],
        description=data["description"],
        tags=data["tags"],
        plugins=data["plugins"],
        inputs=inputs,
        prompts=data["prompts"],
    )
    book.text = _guide(book, view)
    return book


def build_promptbooks(root: Path, view: dict) -> list[Promptbook]:
    books = [build_promptbook(b, Path(root), view) for b in promptbook_ids(root)]
    names = [b.name for b in books]
    for book in books:
        if names.count(book.name) > 1:
            raise ScaError(f"{PROMPTBOOKS_DIR.as_posix()}: two promptbooks are named {book.name!r}")
    return books


def _block(text: str) -> list[str]:
    return ["```text", text, "```", ""]


def _cell(text: object) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _guide(book: Promptbook, view: dict) -> str:
    keep_going = [n for n, p in enumerate(book.prompts, 1) if p.get("continue_on_failure")]
    lines = [
        f"# {book.name}: promptbook guide",
        "",
        f"Generated from `{PROMPTBOOKS_DIR.as_posix()}/{book.id}.yaml` (version {book.version}) for "
        f"profile `{view['id']}`. Do not edit: change the source and render again.",
        "",
        "Security Copilot has no import for promptbooks. The first time, you make one from a session. "
        "After that, a new version is an edit in place.",
        "",
        "## Create it",
        "",
        f"1. Turn on these plugins: {', '.join(f'**{p}**' for p in book.plugins)}.",
        "2. Select **History**, **New session**, and run the prompts below in order. "
        + ("Type a real value in place of each input. " if book.inputs else "")
        + "This spends SCUs.",
        "3. Select the box above the prompts to include them all, then **Create promptbook**.",
        "4. Paste the name, tags and description below.",
        "5. Edit each prompt and paste its text from below, so that the "
        + ("inputs are back in angle brackets." if book.inputs else "text matches this guide."),
    ]
    step = 6
    if book.inputs:
        lines.append(f"{step}. Check that **Inputs you'll need** lists exactly the inputs below.")
        step += 1
    if keep_going:
        lines.append(
            f"{step}. Turn on **Continue on failure** (the pencil icon) for prompt"
            f"{'s' if len(keep_going) > 1 else ''} {', '.join(map(str, keep_going))}."
        )
        step += 1
    lines += [
        f"{step}. Choose **Just me**, select **Create**, then **View** to test it.",
        f"{step + 1}. When the answers are right, open **Details**, **Share**, "
        "to give it to your organisation.",
        "",
        "## Update it",
        "",
        "Open the **Promptbook library**, the ellipsis beside the promptbook, **Edit**. Paste what "
        "changed since the version you have, then **Save**. Only a promptbook you can edit shows this.",
        "",
        f"Source: <{LEARN}/build-promptbooks>.",
        "",
        "## Name",
        "",
        *_block(book.name),
        "## Tags",
        "",
        "Press Enter after each one.",
        "",
        *_block("\n".join(book.tags)),
        "## Description",
        "",
        *_block(book.description),
    ]
    if book.inputs:
        lines += ["## Inputs", "", "| Input | What it is | Example |", "|---|---|---|"]
        lines += [
            f"| `<{i['name']}>` | {_cell(i['description'])} | {_cell(i['example'])} |" for i in book.inputs
        ]
        lines.append("")
    lines += ["## Prompts", ""]
    for number, prompt in enumerate(book.prompts, 1):
        suffix = " (continue on failure)" if prompt.get("continue_on_failure") else ""
        lines += [f"### Prompt {number}{suffix}", "", *_block(prompt["prompt"])]
    lines += [
        "## What to know",
        "",
        "- It reads as the person who runs it. Someone with fewer permissions gets a shorter answer.",
        "- Every prompt spends SCUs each time the promptbook runs. Measure a run before you share it.",
        "- Answers vary between runs. Check them against the portal before acting.",
    ]
    return "\n".join(lines) + "\n"


def write_promptbooks(books: list[Promptbook], root: Path, out_dir: Path, profile_id: str) -> list[dict]:
    """Rebuild `<out_dir>/promptbooks/` and return one inventory entry per promptbook."""
    dest = Path(out_dir) / PROMPTBOOKS_OUT
    if dest.is_dir():
        shutil.rmtree(dest)
    entries = []
    for book in books:
        dest.mkdir(parents=True, exist_ok=True)
        data = book.text.encode("utf-8")
        (dest / book.filename).write_bytes(data)
        entries.append(
            {
                "id": book.id,
                "kind": "promptbook",
                "platform": PLATFORM,
                "version": book.version,
                "profile": profile_id,
                "dir": rel(dest, root),
                "status": "rendered",
                "files": {book.filename: hashlib.sha256(data).hexdigest()},
                "prompts": len(book.prompts),
                "inputs": [i["name"] for i in book.inputs],
            }
        )
    return entries


def lint_promptbooks(root: Path, view: dict, rendered_dir: Path) -> list[str]:
    """Errors: a source that cannot ship, or a rendered guide that is missing, stale or left over."""
    try:
        books = build_promptbooks(root, view)
    except ScaError as exc:
        return [str(exc)]
    errors = []
    folder = rendered_root(Path(rendered_dir)) / PROMPTBOOKS_OUT
    for book in books:
        path = folder / book.filename
        if not path.is_file():
            errors.append(f"{rel(path, root)}: missing; render profile {view['id']} first")
        elif path.read_text(encoding="utf-8") != book.text:
            errors.append(
                f"{rel(path, root)}: differs from a fresh render; render profile {view['id']} again"
            )
    expected = {b.filename for b in books}
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if path.name not in expected:
                errors.append(f"{rel(path, root)}: rendered output with no promptbook source; delete it")
    return errors


def package_promptbooks(root: Path, view: dict, rendered_dir: Path, dist_dir: Path) -> list[Path]:
    """Copy each rendered guide to `<dist>/security-copilot/promptbooks/<id>-<version>.md`."""
    folder = rendered_root(Path(rendered_dir)) / PROMPTBOOKS_OUT
    dest = platform_dir(Path(dist_dir)) / PROMPTBOOKS_OUT
    written = []
    for book in build_promptbooks(root, view):
        source = folder / book.filename
        if not source.is_file():
            continue  # not rendered yet: lint says so
        if source.read_text(encoding="utf-8") != book.text:
            raise ScaError(
                f"{rel(source, root)}: differs from a fresh render; render profile {view['id']} again"
            )
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / f"{book.id}-{book.version}.md"
        target.write_bytes(source.read_bytes())
        written.append(target)
    return written
