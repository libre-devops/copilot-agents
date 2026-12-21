"""Render: every substitution, build-time removal, targets, settings and determinism."""

from __future__ import annotations

import pytest
import sca
import yaml
from sca_helpers import AGENT, agent_dir, edit_file, has_skill, read_agent, skill, write_agent


def render(profile, root, **kwargs):
    out = sca.output_dir(profile["id"], root)
    entries = sca.render(profile, root, out, **kwargs)
    path = out / AGENT / "AgentManifest.yaml"
    manifest = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None
    return entries, manifest, out


def test_default_profile_writes_manifest_and_guide(repo, profile):
    entries, manifest, out = render(profile, repo)
    assert out == repo / "rendered" / "security-copilot"
    assert (out / AGENT / "BUILD-GUIDE.md").is_file()
    entry = entries[0]
    assert entry["id"] == AGENT and entry["status"] == "rendered" and entry["version"] == "1.2.0"
    assert set(entry["files"]) == {"AgentManifest.yaml", "BUILD-GUIDE.md"}
    assert "version" not in manifest


def test_other_profiles_render_under_build(repo, lab):
    _, manifest, out = render(lab, repo)
    assert out == repo / "build" / "lab" / "security-copilot"
    assert manifest is not None


def test_file_include_becomes_block_scalar(repo, profile):
    _, manifest, out = render(profile, repo)
    text = (out / AGENT / "AgentManifest.yaml").read_text(encoding="utf-8")
    assert "Instructions: |-\n" in text
    assert "Template: |-\n" in text
    assert "{{file:" not in text
    assert "## Steps" in skill(manifest, "TriageAlert")["Settings"]["Instructions"]


def test_profile_values_substitute_inside_strings_and_whole_values(repo, profile):
    _, manifest, _ = render(profile, repo)
    instructions = skill(manifest, "TriageAlert")["Settings"]["Instructions"]
    assert "Publisher: Fixture Org." in instructions
    assert manifest["AgentDefinitions"][0]["RequiredSkillsets"] == ["FxFixtureTriage"]
    template = skill(manifest, "GetOpenAlerts")["Settings"]["Template"]
    assert "| top 5 by TimeGenerated desc" in template


def test_whole_value_profile_placeholder_keeps_its_type(repo, profile):
    data = read_agent(repo)
    data["AgentDefinitions"][0]["Triggers"][0]["DefaultPeriodSeconds"] = (
        "{{profile.security_copilot.max_items}}"
    )
    data["AgentDefinitions"][0]["AgentSingleInstanceConstraint"] = "{{profile.security_copilot.max_items}}"
    write_agent(repo, data)
    _, manifest, _ = render(profile, repo)
    assert manifest["AgentDefinitions"][0]["AgentSingleInstanceConstraint"] == 5


def test_dataset_expands_to_the_backend_order_adapter_in_parentheses(repo, profile):
    _, manifest, _ = render(profile, repo)
    settings = skill(manifest, "GetOpenAlerts")["Settings"]
    assert settings["Target"] == "Defender"
    assert "(\n    FixtureAlertInfo\n" in settings["Template"]
    assert "{{dataset:" not in settings["Template"]


def test_backend_order_decides_the_adapter(repo, profile):
    profile["backend"] = ["sentinel", "defender"]
    _, manifest, _ = render(profile, repo)
    settings = skill(manifest, "GetOpenAlerts")["Settings"]
    assert settings["Target"] == "Sentinel"
    assert "FixtureSecurityAlert" in settings["Template"]


def test_null_adapter_falls_through_to_the_next_backend(repo, profile):
    _, manifest, _ = render(profile, repo)
    assert skill(manifest, "GetSignInContext")["Settings"]["Target"] == "Sentinel"


def test_profile_picks_an_adapter(repo, profile):
    profile["datasets"] = {"alerts": {"adapter": "sentinel"}}
    _, manifest, _ = render(profile, repo)
    assert "FixtureSecurityAlert" in skill(manifest, "GetOpenAlerts")["Settings"]["Template"]


def test_profile_picks_a_missing_adapter_fails(repo, profile):
    profile["datasets"] = {"signins": {"adapter": "defender"}}
    with pytest.raises(sca.ScaError, match="no 'defender' adapter"):
        render(profile, repo)


def test_profile_query_override_with_and_without_target(repo, profile):
    profile["datasets"] = {"alerts": {"query": "OwnAlerts_CL\n| project-rename AlertId = Id"}}
    _, manifest, _ = render(profile, repo)
    settings = skill(manifest, "GetOpenAlerts")["Settings"]
    assert "OwnAlerts_CL" in settings["Template"]
    assert settings["Target"] == "Defender"  # the adapter the backend order would have picked
    profile["datasets"] = {"alerts": {"query": "OwnAlerts_CL", "target": "Sentinel"}}
    _, manifest, _ = render(profile, repo)
    assert skill(manifest, "GetOpenAlerts")["Settings"]["Target"] == "Sentinel"
    assert "(OwnAlerts_CL)" in skill(manifest, "GetOpenAlerts")["Settings"]["Template"]


def test_a_one_line_query_with_a_comment_keeps_its_closing_parenthesis(repo, profile):
    profile["datasets"] = {"alerts": {"query": "OwnAlerts_CL // the organisation's own table"}}
    _, manifest, _ = render(profile, repo)
    template = skill(manifest, "GetOpenAlerts")["Settings"]["Template"]
    assert "(\n    OwnAlerts_CL // the organisation's own table\n)" in template


def test_list_from_values_is_a_datatable(repo, profile):
    _, manifest, _ = render(profile, repo)
    template = skill(manifest, "GetSignInContext")["Settings"]["Template"]
    assert (
        'let privileged = (datatable(Value: string) ["admin@fixture.example", "root@fixture.example"]);'
        in template
    )


def test_list_from_watchlist_projects_value_from_search_key(repo, profile):
    profile["lists"] = {"privileged_accounts": {"watchlist": "PrivilegedAccounts"}}
    _, manifest, _ = render(profile, repo)
    template = skill(manifest, "GetSignInContext")["Settings"]["Template"]
    assert "(_GetWatchlist('PrivilegedAccounts') | project Value = SearchKey)" in template


def test_list_from_query(repo, profile):
    profile["lists"] = {"privileged_accounts": {"query": "Admins_CL | project Value = Upn"}}
    _, manifest, _ = render(profile, repo)
    assert "(Admins_CL | project Value = Upn)" in skill(manifest, "GetSignInContext")["Settings"]["Template"]


def test_list_from_a_dataset_file(repo, profile):
    (repo / "datasets" / "privileged_accounts.yaml").write_text(
        "name: privileged_accounts\ndescription: Privileged accounts.\n"
        "columns:\n  - {name: Value, type: string}\n"
        "adapters:\n  sentinel:\n    target: Sentinel\n    query: Priv_CL | project Value = Upn\n",
        encoding="utf-8",
    )
    profile["lists"] = {}
    _, manifest, _ = render(profile, repo)
    assert "(Priv_CL | project Value = Upn)" in skill(manifest, "GetSignInContext")["Settings"]["Template"]


def test_profile_picks_a_list_adapter_by_name(repo, profile):
    (repo / "datasets" / "privileged_accounts.yaml").write_text(
        "name: privileged_accounts\ndescription: Privileged accounts.\n"
        "columns:\n  - {name: Value, type: string}\n"
        "adapters:\n  sentinel:\n    target: Sentinel\n    query: Priv_CL | project Value = Upn\n"
        "  hr_feed:\n    target: Sentinel\n    query: HrAdmins_CL | project Value = Upn\n",
        encoding="utf-8",
    )
    profile["lists"] = {"privileged_accounts": {"adapter": "hr_feed"}}
    _, manifest, _ = render(profile, repo)
    template = skill(manifest, "GetSignInContext")["Settings"]["Template"]
    assert "(HrAdmins_CL | project Value = Upn)" in template
    assert "Priv_CL" not in template


def test_profile_picks_a_missing_list_adapter_fails(repo, profile):
    profile["lists"] = {"privileged_accounts": {"adapter": "hr_feed"}}
    with pytest.raises(sca.ScaError, match="no 'hr_feed' adapter"):
        render(profile, repo)


MIX = (
    "| where IsOwnDetection\n"
    "| join kind=leftanti ({{dataset:signins}}) on $left.AccountUpn == $right.TargetUsername"
)


def test_datasets_on_two_targets_in_one_skill_fail(repo, profile):
    # alerts resolves to Defender and signins to Sentinel.
    edit_file(agent_dir(repo) / "kql" / "GetOpenAlerts.kql", "| where IsOwnDetection", MIX)
    with pytest.raises(
        sca.ScaError,
        match=r"skill GetOpenAlerts mixes KQL targets \(dataset alerts -> Defender, dataset signins",
    ):
        render(profile, repo)


def test_a_watchlist_on_a_defender_skill_fails_with_the_fix(repo, profile):
    edit_file(
        agent_dir(repo) / "kql" / "GetOpenAlerts.kql",
        "| where IsOwnDetection",
        "| where AccountUpn in ({{list:privileged_accounts}})",
    )
    profile["lists"] = {"privileged_accounts": {"watchlist": "PrivilegedAccounts"}}
    with pytest.raises(sca.ScaError) as exc:
        render(profile, repo)
    assert str(exc.value) == (
        f"security-copilot/agents/{AGENT}: skill GetOpenAlerts: list privileged_accounts is the Microsoft "
        "Sentinel watchlist PrivilegedAccounts, but the skill runs on Defender, which has no watchlists. "
        "In profile default, give lists.privileged_accounts as values: [...] or as a query with target: "
        "Defender, or read the skill's datasets from Sentinel"
    )


def test_a_watchlist_on_a_sentinel_skill_works(repo, profile):
    profile["datasets"] = {"alerts": {"adapter": "sentinel"}}
    edit_file(
        agent_dir(repo) / "kql" / "GetOpenAlerts.kql",
        "| where IsOwnDetection",
        "| where AccountUpn in ({{list:privileged_accounts}})",
    )
    profile["lists"] = {"privileged_accounts": {"watchlist": "PrivilegedAccounts"}}
    _, manifest, _ = render(profile, repo)
    for name in ("GetOpenAlerts", "GetSignInContext"):
        settings = skill(manifest, name)["Settings"]
        assert settings["Target"] == "Sentinel"
        assert "_GetWatchlist('PrivilegedAccounts')" in settings["Template"]


KNOWN_HOSTS = """name: known_hosts
description: Hosts the SOC knows.
columns:
  - {name: Value, type: string}
adapters:
  defender:
    target: Defender
    query: DeviceInfo | distinct Value = DeviceName
  sentinel:
    target: Sentinel
    query: Heartbeat | distinct Value = Computer
"""


def test_a_list_follows_the_target_of_each_skill_that_reads_it(repo, profile):
    (repo / "datasets" / "known_hosts.yaml").write_text(KNOWN_HOSTS, encoding="utf-8")
    edit_file(
        agent_dir(repo) / "kql" / "GetOpenAlerts.kql",
        "| where IsOwnDetection",
        "| where IsOwnDetection and AccountUpn !in ({{list:known_hosts}}) and AccountUpn !in "
        "({{list:privileged_accounts}})",
    )
    edit_file(
        agent_dir(repo) / "kql" / "GetSignInContext.kql",
        "let privileged",
        "let hosts = {{list:known_hosts}};\nlet privileged",
    )
    _, manifest, _ = render(profile, repo)
    alerts = skill(manifest, "GetOpenAlerts")["Settings"]
    signins = skill(manifest, "GetSignInContext")["Settings"]
    assert (
        alerts["Target"] == "Defender" and "(DeviceInfo | distinct Value = DeviceName)" in alerts["Template"]
    )
    assert (
        signins["Target"] == "Sentinel" and "(Heartbeat | distinct Value = Computer)" in signins["Template"]
    )
    # Literal values run on either target.
    assert (
        '(datatable(Value: string) ["admin@fixture.example", "root@fixture.example"])' in alerts["Template"]
    )
    assert (
        '(datatable(Value: string) ["admin@fixture.example", "root@fixture.example"])' in signins["Template"]
    )


def test_a_list_without_an_adapter_for_the_skill_target_removes_the_skill(repo, profile):
    (repo / "datasets" / "known_hosts.yaml").write_text(KNOWN_HOSTS.split("  sentinel:")[0], encoding="utf-8")
    edit_file(
        agent_dir(repo) / "kql" / "GetSignInContext.kql",
        "let privileged",
        "let hosts = {{list:known_hosts}};\nlet privileged",
    )
    entries, manifest, _ = render(profile, repo)
    assert not has_skill(manifest, "GetSignInContext")
    assert entries[0]["removed_skills"] == ["GetSignInContext"]
    assert entries[0]["not_configured"] == ["known_hosts"]


def test_a_declared_target_steers_a_skill_that_reads_only_lists(repo, profile):
    data = read_agent(repo)
    skill(data, "GetOpenAlerts")["Settings"]["Template"] = "{{list:privileged_accounts}}"
    skill(data, "GetOpenAlerts")["Settings"]["Target"] = "Defender"
    write_agent(repo, data)
    profile["lists"] = {"privileged_accounts": {"watchlist": "PrivilegedAccounts"}}
    with pytest.raises(sca.ScaError, match="skill GetOpenAlerts: list privileged_accounts is the Microsoft"):
        render(profile, repo)


def test_declared_target_must_match_the_datasets(repo, profile):
    data = read_agent(repo)
    skill(data, "GetOpenAlerts")["Settings"]["Target"] = "Sentinel"
    write_agent(repo, data)
    with pytest.raises(sca.ScaError, match="declares Target Sentinel"):
        render(profile, repo)


def test_sentinel_target_gets_workspace_settings(repo, profile):
    _, manifest, _ = render(profile, repo)
    settings = skill(manifest, "GetSignInContext")["Settings"]
    for key in ("TenantId", "SubscriptionId", "ResourceGroupName", "WorkspaceName"):
        assert settings[key] == "{{" + key + "}}"
    names = [s["Name"] for s in manifest["Descriptor"]["Settings"]]
    assert names == ["TenantId", "SubscriptionId", "ResourceGroupName", "WorkspaceName"]
    assert all(s["Description"] and s["Required"] is True for s in manifest["Descriptor"]["Settings"])
    assert manifest["Descriptor"]["SupportedAuthTypes"] == ["None"]
    assert "TenantId" not in skill(manifest, "GetOpenAlerts")["Settings"]


def test_defender_only_needs_no_settings(repo, profile):
    profile["datasets"] = {"signins": None}
    _, manifest, _ = render(profile, repo)
    assert "Settings" not in manifest["Descriptor"]
    assert "SupportedAuthTypes" not in manifest["Descriptor"]


def test_existing_descriptor_settings_are_kept(repo, profile):
    data = read_agent(repo)
    data["Descriptor"]["Settings"] = [
        {"Name": "WorkspaceName", "Label": "Own label", "Description": "Own text."}
    ]
    write_agent(repo, data)
    _, manifest, _ = render(profile, repo)
    settings = manifest["Descriptor"]["Settings"]
    assert settings[0]["Label"] == "Own label"
    assert [s["Name"] for s in settings].count("WorkspaceName") == 1


def test_null_dataset_removes_its_skills_and_child_entries(repo, lab):
    entries, manifest, _ = render(lab, repo)
    assert not has_skill(manifest, "GetSignInContext")
    assert "ChildSkills" not in skill(manifest, "TriageAlert")
    assert entries[0]["removed_skills"] == ["GetSignInContext"]
    assert entries[0]["not_configured"] == ["signins"]
    instructions = skill(manifest, "TriageAlert")["Settings"]["Instructions"]
    assert "Not assessed: signins is not configured in this deployment." in instructions
    assert "{{not_configured}}" not in instructions
    guide = (sca.output_dir("lab", repo) / AGENT / "BUILD-GUIDE.md").read_text(encoding="utf-8")
    assert "`GetSignInContext`" in guide and "signins" in guide


def test_qualified_child_skill_entries_are_removed_too(repo, lab):
    data = read_agent(repo)
    skill(data, "TriageAlert")["ChildSkills"] = [
        "{{profile.security_copilot.descriptor_prefix}}FixtureTriage.GetSignInContext",
        "GetOpenAlerts",
    ]
    write_agent(repo, data)
    _, manifest, _ = render(lab, repo)
    assert skill(manifest, "TriageAlert")["ChildSkills"] == ["GetOpenAlerts"]


def test_null_list_removes_its_skills(repo, profile):
    profile["lists"] = {"privileged_accounts": None}
    entries, manifest, _ = render(profile, repo)
    assert not has_skill(manifest, "GetSignInContext")
    assert entries[0]["not_configured"] == ["privileged_accounts"]


def test_dataset_with_no_adapter_for_the_backends_is_off(repo, profile):
    profile["backend"] = ["defender"]
    _, manifest, _ = render(profile, repo)
    assert not has_skill(manifest, "GetSignInContext")
    guide = (sca.output_dir("default", repo) / AGENT / "BUILD-GUIDE.md").read_text(encoding="utf-8")
    assert "no adapter for backends defender" in guide


def test_everything_configured_says_so(repo, profile):
    _, manifest, _ = render(profile, repo)
    instructions = skill(manifest, "TriageAlert")["Settings"]["Instructions"]
    assert "All datasets this agent reads are configured in this deployment." in instructions


def test_fetch_skill_removed_skips_the_agent(repo, profile, tmp_path):
    profile["datasets"] = {"alerts": None}
    out = sca.output_dir("default", repo)
    (out / AGENT).mkdir(parents=True)
    (out / AGENT / "AgentManifest.yaml").write_text("stale", encoding="utf-8")
    entries = sca.render(profile, repo, out)
    assert entries[0]["status"] == "skipped"
    assert "alerts" in entries[0]["reason"]
    assert not (out / AGENT).exists()


def test_cadence_comes_from_the_profile_and_uses_the_export_spelling(repo, profile, lab):
    _, manifest, _ = render(profile, repo)
    trigger = manifest["AgentDefinitions"][0]["Triggers"][0]
    assert trigger["DefaultPollPeriodSeconds"] == 0  # source says 600; the default is off
    assert "DefaultPeriodSeconds" not in trigger
    _, manifest, _ = render(lab, repo)
    assert manifest["AgentDefinitions"][0]["Triggers"][0]["DefaultPollPeriodSeconds"] == 3600


def test_bad_cadence_fails(repo, profile):
    profile["security_copilot"]["cadence_seconds"] = {AGENT: -1}
    with pytest.raises(sca.ScaError, match="whole number of seconds"):
        render(profile, repo)


def test_interactive_trigger_stays_off(repo, lab):
    data = read_agent(repo)
    definition = data["AgentDefinitions"][0]
    definition["PromptSkill"] = "{{profile.security_copilot.descriptor_prefix}}FixtureTriage.TriageAlert"
    definition["Triggers"][0].pop("FetchSkill")
    write_agent(repo, data)
    _, manifest, _ = render(lab, repo)
    assert manifest["AgentDefinitions"][0]["Triggers"][0]["DefaultPollPeriodSeconds"] == 0


def test_format_agent_and_publisher_product_from_the_profile(repo, profile):
    _, manifest, _ = render(profile, repo)
    assert [g["Format"] for g in manifest["SkillGroups"]] == ["KQL", "Agent"]
    definition = manifest["AgentDefinitions"][0]
    assert definition["Publisher"] == "Fixture Org"  # the source says Custom
    assert definition["Product"] == "Fixture Agents"


def test_descriptor_prefix_is_added_and_references_follow(repo, profile):
    data = read_agent(repo)
    text = yaml.safe_dump(data, sort_keys=False).replace("{{profile.security_copilot.descriptor_prefix}}", "")
    (agent_dir(repo) / "agent.yaml").write_text(text, encoding="utf-8")
    _, manifest, _ = render(profile, repo)
    assert manifest["Descriptor"]["Name"] == "FxFixtureTriage"
    definition = manifest["AgentDefinitions"][0]
    assert definition["RequiredSkillsets"] == ["FxFixtureTriage"]
    assert definition["Triggers"][0]["FetchSkill"] == "FxFixtureTriage.GetOpenAlerts"


def test_render_is_deterministic_and_independent_of_source_key_order(repo, profile):
    _, _, out = render(profile, repo)
    first = (out / AGENT / "AgentManifest.yaml").read_bytes()
    render(profile, repo)
    assert (out / AGENT / "AgentManifest.yaml").read_bytes() == first
    data = read_agent(repo)
    shuffled = {k: data[k] for k in reversed(list(data))}
    for group in shuffled["SkillGroups"]:
        for s in group["Skills"]:
            for key in list(s):
                s[key] = s.pop(key) if key != "Name" else s[key]
    write_agent(repo, shuffled)
    render(profile, repo)
    assert (out / AGENT / "AgentManifest.yaml").read_bytes() == first


def test_output_has_no_anchors_and_a_fixed_top_level_order(repo, profile):
    data = read_agent(repo)
    inputs = skill(data, "GetOpenAlerts")["Inputs"]
    skill(data, "GetSignInContext")["Inputs"][1] = inputs[0]  # the same object twice
    write_agent(repo, data)
    _, _, out = render(profile, repo)
    text = (out / AGENT / "AgentManifest.yaml").read_text(encoding="utf-8")
    assert "&id" not in text and "*id" not in text
    keys = [line for line in text.splitlines() if line and not line.startswith((" ", "#"))]
    assert keys == ["Descriptor:", "SkillGroups:", "AgentDefinitions:"]


def test_glob_include_joins_files_in_order_and_skips_readme(repo, profile):
    sop = repo / "security-copilot" / "sop"
    sop.mkdir(parents=True)
    (sop / "b.md").write_text("second", encoding="utf-8")
    (sop / "a.md").write_text("first", encoding="utf-8")
    (sop / "README.md").write_text("not content", encoding="utf-8")
    data = read_agent(repo)
    data["SkillGroups"].append(
        {
            "Format": "GPT",
            "Skills": [
                {
                    "Name": "GetSopGuidance",
                    "Description": "Returns the SOP library.",
                    "Settings": {"ModelName": "gpt-4.1", "Template": "{{file:../../sop/*.md}}"},
                }
            ],
        }
    )
    write_agent(repo, data)
    _, manifest, _ = render(profile, repo)
    assert skill(manifest, "GetSopGuidance")["Settings"]["Template"] == "first\n\nsecond"


def test_folder_and_nested_inline_includes(repo, profile):
    sop = repo / "security-copilot" / "sop"
    sop.mkdir(parents=True)
    (sop / "b.md").write_text("second", encoding="utf-8")
    (sop / "a.md").write_text("first", encoding="utf-8")
    (sop / "README.md").write_text("not content", encoding="utf-8")
    prompts = agent_dir(repo) / "prompts"
    prompts.mkdir()
    (prompts / "GetSop.md").write_text("Library:\n\n{{file:../../../sop}}\n\nEnd.", encoding="utf-8")
    data = read_agent(repo)
    data["SkillGroups"].append(
        {
            "Format": "GPT",
            "Skills": [
                {
                    "Name": "GetSopGuidance",
                    "Description": "Returns the SOP library.",
                    "Settings": {"ModelName": "gpt-4.1", "Template": "{{file:prompts/GetSop.md}}"},
                }
            ],
        }
    )
    write_agent(repo, data)
    _, manifest, _ = render(profile, repo)
    assert skill(manifest, "GetSopGuidance")["Settings"]["Template"] == "Library:\n\nfirst\n\nsecond\n\nEnd."


def test_self_including_file_stops(repo, profile):
    (agent_dir(repo) / "loop.md").write_text("again {{file:loop.md}}", encoding="utf-8")
    data = read_agent(repo)
    skill(data, "TriageAlert")["Settings"]["Instructions"] = "{{file:loop.md}}"
    write_agent(repo, data)
    with pytest.raises(sca.ScaError, match="nested more than 5 deep"):
        render(profile, repo)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("{{file:missing.md}}", "not found"),
        ("{{file:../../../../../outside.md}}", "outside the repository|not found"),
        ("prefix {{file:instructions.md}}", "must be the whole value"),
        ("{{file:nothing/*.md}}", "matches no file"),
    ],
)
def test_bad_file_placeholders_fail(repo, profile, value, message):
    (repo.parent / "outside.md").write_text("x", encoding="utf-8")
    data = read_agent(repo)
    skill(data, "TriageAlert")["Settings"]["Instructions"] = value
    write_agent(repo, data)
    with pytest.raises(sca.ScaError, match=message):
        render(profile, repo)


def test_unknown_profile_path_fails(repo, profile):
    edit_file(agent_dir(repo) / "instructions.md", "Publisher:", "Owner: {{profile.security_copilot.owner}}.")
    with pytest.raises(sca.ScaError, match="no value for profile.security_copilot.owner"):
        render(profile, repo)


def test_undeclared_dataset_and_list_fail(repo, profile):
    edit_file(agent_dir(repo) / "kql" / "GetOpenAlerts.kql", "{{dataset:alerts}}", "{{dataset:nothing}}")
    with pytest.raises(sca.ScaError, match="dataset 'nothing' is not declared"):
        render(profile, repo)


def test_undeclared_list_fails(repo, profile):
    profile["lists"] = {}
    with pytest.raises(sca.ScaError, match="list 'privileged_accounts' is not declared"):
        render(profile, repo)


def test_dataset_placeholder_outside_kql_fails(repo, profile):
    edit_file(agent_dir(repo) / "instructions.md", "## Steps", "## Steps {{dataset:alerts}}")
    with pytest.raises(sca.ScaError, match="belong only in a KQL Template"):
        render(profile, repo)


def test_dash_in_the_output_fails(repo, profile):
    edit_file(agent_dir(repo) / "instructions.md", "## Steps", "## Steps \u2014 in order")
    with pytest.raises(sca.ScaError, match="em dash"):
        render(profile, repo)


def test_bad_version_fails(repo, profile):
    data = read_agent(repo)
    data["version"] = "one"
    write_agent(repo, data)
    with pytest.raises(sca.ScaError, match="semantic version"):
        render(profile, repo)


def test_profile_without_security_copilot_block_fails(repo, profile):
    del profile["security_copilot"]
    with pytest.raises(sca.ScaError, match="no security_copilot block"):
        render(profile, repo)


def test_unknown_agent_fails(repo, profile):
    with pytest.raises(sca.ScaError, match="unknown Security Copilot agent"):
        sca.render(profile, repo, sca.output_dir("default", repo), agents=["nope"])


def test_rendering_all_removes_folders_of_deleted_agents(repo, profile):
    out = sca.output_dir("default", repo)
    (out / "gone").mkdir(parents=True)
    (out / "gone" / "AgentManifest.yaml").write_text("old", encoding="utf-8")
    sca.render(profile, repo, out)
    assert not (out / "gone").exists()


def test_the_caller_profile_is_not_mutated(repo, profile):
    before = yaml.safe_dump(profile)
    render(profile, repo)
    assert yaml.safe_dump(profile) == before


@pytest.mark.parametrize(
    ("source", "rendered"),
    [
        ('"{{profile.security_copilot.max_items}}"', "'5'"),
        ('"{{profile.flag}}"', "'true'"),
        ('"{{profile.ratio}}"', "'0.5'"),
        ("24", "'24'"),
        ("false", "'false'"),
        ("Medium", "Medium"),
    ],
)
def test_every_default_value_renders_as_a_string(repo, profile, source, rendered):
    edit_file(agent_dir(repo) / "agent.yaml", 'DefaultValue: "24"', f"DefaultValue: {source}")
    profile["flag"], profile["ratio"] = True, 0.5
    _, manifest, out = render(profile, repo)
    first = skill(manifest, "GetOpenAlerts")["Inputs"][0]["DefaultValue"]
    assert isinstance(first, str)
    assert f"DefaultValue: {rendered}\n" in (out / AGENT / "AgentManifest.yaml").read_text(encoding="utf-8")


def test_a_list_default_value_fails(repo, profile):
    edit_file(agent_dir(repo) / "agent.yaml", 'DefaultValue: "24"', "DefaultValue: [24]")
    with pytest.raises(
        sca.ScaError, match="LookbackHours DefaultValue must be a string, number or true/false"
    ):
        render(profile, repo)


def test_a_list_ignores_adapters_for_backends_the_profile_does_not_use(repo, profile):
    (repo / "datasets" / "known_hosts.yaml").write_text(
        KNOWN_HOSTS.replace("  sentinel:", "  soar:"), encoding="utf-8"
    )
    edit_file(
        agent_dir(repo) / "kql" / "GetSignInContext.kql",
        "let privileged",
        "let hosts = {{list:known_hosts}};\nlet privileged",
    )
    entries, manifest, out = render(profile, repo)
    assert not has_skill(manifest, "GetSignInContext")
    guide = (out / AGENT / "BUILD-GUIDE.md").read_text(encoding="utf-8")
    assert "no adapter with target Sentinel for backends defender, sentinel" in guide
