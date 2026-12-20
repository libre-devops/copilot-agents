"""Conditional text that stays or goes with a skill.

    {{if skill:GetRuleNotes}}
    Call GetRuleNotes for the rule's tuning notes.
    {{else}}
    Rule notes are not configured here: do not call a tool for them.
    {{end}}

`{{if skill:Name}}` keeps its text when the agent's skill Name survives the render and drops it
when the profile removed the skill. `{{if not skill:Name}}` is the reverse. `{{else}}` is
optional, and blocks nest. A tag alone on its line takes the whole line with it, and a dropped
block between two blank lines leaves one blank line. Name is one of this agent's own skills;
anything else fails the render. The tags work in any text of the manifest, not only instructions.
"""

from __future__ import annotations

import re

from .common import ScaError

TAG_RE = re.compile(
    r"\{\{\s*(?:(?P<if>if)\s+(?P<not>not\s+)?skill:\s*(?P<name>[A-Za-z0-9_.\-]+)|(?P<else>else)|(?P<end>end))\s*\}\}"
)


def _span(text: str, match: re.Match, pos: int) -> tuple[int, int]:
    """The tag's span, widened to its whole line when nothing else is on that line."""
    line_start = text.rfind("\n", 0, match.start()) + 1
    line_end = text.find("\n", match.end())
    line_end = len(text) if line_end == -1 else line_end + 1
    if (
        line_start >= pos
        and not text[line_start : match.start()].strip()
        and not text[match.end() : line_end].strip()
    ):
        return line_start, line_end
    return match.start(), match.end()


def apply_conditions(text: str, present: set[str], known: set[str], where: str) -> str:
    """Resolve every {{if skill:...}} block in `text`. `present` holds the skills that survive the
    render; `known` holds every skill of the agent's source."""
    if "{{" not in text or not TAG_RE.search(text):
        return text
    out: list[str] = []
    stack: list[dict] = []
    pos = 0
    dropped = False  # text was dropped since the last kept text

    def keep(segment: str) -> None:
        nonlocal dropped
        if dropped:
            # A dropped block between two blank lines leaves one blank line, not two.
            kept = "".join(out)
            while segment.startswith("\n") and (kept.endswith("\n\n") or kept == ""):
                segment = segment[1:]
        if segment:
            out.append(segment)
            dropped = False

    for match in TAG_RE.finditer(text):
        start, end = _span(text, match, pos)
        if all(frame["on"] for frame in stack):
            keep(text[pos:start])
        elif text[pos:start].strip():
            dropped = True
        pos = end
        if match.group("if"):
            name = match.group("name")
            if name not in known:
                raise ScaError(f"{where}: {match.group(0)} names {name}, which is not a skill of this agent")
            stack.append(
                {"on": (name in present) != bool(match.group("not")), "else": False, "tag": match.group(0)}
            )
        elif match.group("else"):
            if not stack or stack[-1]["else"]:
                raise ScaError(f"{where}: {{{{else}}}} without its {{{{if skill:...}}}}")
            stack[-1]["on"] = not stack[-1]["on"]
            stack[-1]["else"] = True
        else:
            if not stack:
                raise ScaError(f"{where}: {{{{end}}}} without its {{{{if skill:...}}}}")
            stack.pop()
    if stack:
        raise ScaError(f"{where}: {stack[-1]['tag']} has no {{{{end}}}}")
    keep(text[pos:])
    return "".join(out)
