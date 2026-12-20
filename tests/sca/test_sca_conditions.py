"""{{if skill:X}} blocks: text that stays or goes with a skill."""

from __future__ import annotations

import pytest
import sca
import yaml
from sca.conditions import apply_conditions
from sca_helpers import AGENT, agent_dir, edit_file

KNOWN = {"GetRuleNotes", "GetTicketState", "TriageAlert"}


def run(text, present=KNOWN):
    return apply_conditions(text, set(present), KNOWN, "agent")


BLOCK = """Steps:
{{if skill:GetRuleNotes}}
1. Call GetRuleNotes.
{{else}}
1. Rule notes are not assessed here.
{{end}}
2. Decide."""


def test_block_stays_with_its_skill():
    assert run(BLOCK) == "Steps:\n1. Call GetRuleNotes.\n2. Decide."


def test_else_takes_over_when_the_skill_is_removed():
    assert run(BLOCK, KNOWN - {"GetRuleNotes"}) == "Steps:\n1. Rule notes are not assessed here.\n2. Decide."


def test_a_dropped_block_leaves_one_blank_line():
    text = "A\n\n{{if skill:GetRuleNotes}}\nCall GetRuleNotes.\n{{end}}\n\nB"
    assert run(text, set()) == "A\n\nB"
    assert run(text) == "A\n\nCall GetRuleNotes.\n\nB"
    assert run("{{if skill:GetRuleNotes}}\nNotes.\n{{end}}\n\nB", set()) == "B"


def test_not_and_inline_and_nesting():
    text = (
        "Read{{if not skill:GetTicketState}} no ticket state{{end}}.\n"
        "{{if skill:GetRuleNotes}}\nNotes{{if skill:GetTicketState}} and tickets{{end}}.\n{{end}}\n"
    )
    assert run(text) == "Read.\nNotes and tickets.\n"
    assert run(text, {"GetRuleNotes"}) == "Read no ticket state.\nNotes.\n"
    assert run(text, set()) == "Read no ticket state.\n"


def test_text_without_tags_is_untouched():
    text = "Use {{AlertId}} and {{Severity}}."
    assert run(text) is text


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{{if skill:GetRuelNotes}}x{{end}}", "names GetRuelNotes, which is not a skill of this agent"),
        ("{{if skill:GetRuleNotes}}x", "has no {{end}}"),
        ("x{{end}}", "{{end}} without its {{if skill:...}}"),
        ("{{else}}x", "{{else}} without its {{if skill:...}}"),
        ("{{if skill:GetRuleNotes}}a{{else}}b{{else}}c{{end}}", "{{else}} without its {{if skill:...}}"),
    ],
)
def test_mistakes_fail(text, message):
    with pytest.raises(
        sca.ScaError, match=message.replace("{", r"\{").replace("}", r"\}").replace(".", r"\.")
    ):
        run(text)


def rendered_instructions(profile, root):
    out = sca.output_dir(profile["id"], root)
    sca.render(profile, root, out)
    manifest = yaml.safe_load((out / AGENT / "AgentManifest.yaml").read_text(encoding="utf-8"))
    groups = [g for g in manifest["SkillGroups"] if g["Format"] == "Agent"]
    return groups[0]["Skills"][0]["Settings"]["Instructions"]


def test_render_keeps_the_block_when_the_profile_keeps_the_skill(repo, profile):
    text = rendered_instructions(profile, repo)
    assert "1. **Context.** Run GetSignInContext for {{AccountUpn}}" in text
    assert "not assessed here" not in text and "{{if" not in text and "{{end}}" not in text


def test_render_drops_the_block_with_the_skill(repo, lab):
    text = rendered_instructions(lab, repo)
    assert "GetSignInContext" not in text
    assert (
        "## Steps\n\n1. **Context.** Sign-in context is not assessed here: do not call a tool for it.\n2."
        in text
    )


def test_an_unknown_skill_fails_the_render(repo, profile):
    edit_file(agent_dir(repo) / "instructions.md", "{{if skill:GetSignInContext}}", "{{if skill:GetSignins}}")
    with pytest.raises(sca.ScaError, match="names GetSignins, which is not a skill of this agent"):
        sca.render(profile, repo, sca.output_dir("default", repo))
