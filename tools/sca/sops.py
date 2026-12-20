"""Lint the SOP library (security-copilot/sop/) against its structure contract (its README).

Checks: the title carries a unique SOP id in a known area, the "Applies when:" classifier line
exists, every required section is present and in order, no `{{` sequence appears (the renderer
and Security Copilot both treat it as a placeholder), each SOP stays inside the line budget, and
the whole library stays inside the budget for the one template it is included in.
"""

from __future__ import annotations

import re
from pathlib import Path

REQUIRED_SECTIONS = [
    "## Immediate checks (first 15 minutes)",
    "## Containment (requires human approval)",
    "## Evidence to capture",
    "## Escalation",
    "## Close criteria",
]
TITLE_RE = re.compile(r"\A# SOP: .+ \((SOP-([A-Z]+)-\d{3})\)[ \t]*$", re.M)
# The pinned area vocabulary. Adding an area is deliberate: extend this set in the same change that
# adds the first SOP using it.
ALLOWED_AREAS = {"CRED", "DEFAULT", "EXFIL", "MAL", "PHISH", "SIGNIN"}
LINE_BUDGET = 90
# Headroom under the 80,000 character template limit for the rest of the template.
LIBRARY_BUDGET = 60_000
DASHES = ("\u2013", "\u2014")


def lint_sops(sop_dir: Path) -> tuple[list[str], list[str], dict]:
    """Errors, warnings and a summary for the SOP library in `sop_dir`."""
    errors: list[str] = []
    warnings: list[str] = []
    files = sorted(p for p in sop_dir.glob("*.md") if p.name != "README.md")
    if not files:
        return [f"{sop_dir}: no SOP files"], warnings, {"files": 0, "characters": 0}
    seen: dict[str, str] = {}
    total = 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        total += len(text)
        name = path.name
        match = TITLE_RE.search(text)
        if not match:
            errors.append(f"{name}: the first line must be '# SOP: <name> (SOP-AREA-NNN)'")
        else:
            sop_id, area = match.group(1), match.group(2)
            if sop_id in seen:
                errors.append(f"{name}: duplicate id {sop_id} (also in {seen[sop_id]})")
            seen[sop_id] = name
            if area not in ALLOWED_AREAS:
                errors.append(
                    f"{name}: area {area!r} is not one of {sorted(ALLOWED_AREAS)}; extend ALLOWED_AREAS "
                    "in tools/sca/sops.py if this is a new area"
                )
        if not re.search(r"^Applies when: \S", text, re.M):
            errors.append(f"{name}: missing the 'Applies when:' classifier line")
        positions = [text.find(section) for section in REQUIRED_SECTIONS]
        if -1 in positions:
            missing = [s for s, p in zip(REQUIRED_SECTIONS, positions, strict=True) if p == -1]
            errors.append(f"{name}: missing sections {missing}")
        elif positions != sorted(positions):
            errors.append(f"{name}: sections out of contract order")
        if "{{" in text:
            errors.append(
                f"{name}: contains '{{{{', which the renderer and Security Copilot treat as a placeholder"
            )
        for dash in DASHES:
            if dash in text:
                errors.append(f"{name}: contains an em or en dash")
                break
        lines = text.count("\n") + 1
        if lines > LINE_BUDGET:
            errors.append(f"{name}: {lines} lines, over the {LINE_BUDGET} line budget")
    if "default.md" not in {p.name for p in files}:
        warnings.append("no default.md: incidents that match no SOP have nothing to fall back on")
    if total > LIBRARY_BUDGET:
        errors.append(f"the library is {total} characters, over the {LIBRARY_BUDGET} character budget")
    return errors, warnings, {"files": len(files), "ids": len(seen), "characters": total}
