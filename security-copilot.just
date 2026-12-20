# Security Copilot recipes. The justfile imports this file (`import? 'security-copilot.just'`).
#
#   just sca-render                # rendered/security-copilot/<id>/ for the default profile
#   just sca-render acme           # build/acme/security-copilot/<id>/
#   just sca-lint acme             # repo rules: schemas, datasets, tests, guardrails, SOPs
#   just sca-test                  # every KQL skill and dataset adapter case in the Kusto emulator
#   just sca-package acme          # dist/acme/security-copilot/: direct upload YAML and Store zip
#
# ldo runs the emulator cases. Override it to try a local checkout:
#   LDO="uv run --project ../ldo-cli ldo" just sca-test

sca_ldo := env("LDO", "uvx --from libre-devops-helpers==0.17.0 ldo")
sca_kusto_port := env("SCA_KUSTO_PORT", "8080")
sca_kusto_name := env("SCA_KUSTO_NAME", "copilot-agents-kusto")
sca_python := "PYTHONPATH=tools uv run python -m sca"

# Render the Security Copilot agents for a profile. Extra args pass through: agent ids, or --test.
sca-render profile="default" *args:
    {{sca_python}} render --profile {{profile}} {{args}}

# Lint the Security Copilot agents, datasets, KQL cases and SOPs for a profile (render it first).
sca-lint profile="default":
    {{sca_python}} lint --profile {{profile}}

# Run every KQL skill and dataset adapter case in the Kusto emulator (started, or reused if it answers).
sca-test profile="default":
    {{sca_python}} emulator --port {{sca_kusto_port}} --name {{sca_kusto_name}}
    {{sca_python}} render --profile {{profile}} --test
    {{sca_python}} test --profile {{profile}} --ldo "{{sca_ldo}}" --engine http://127.0.0.1:{{sca_kusto_port}}

# Package the rendered Security Copilot agents: <id>-<version>.yaml and <id>-<version>-store.zip.
sca-package profile="default":
    {{sca_python}} package --profile {{profile}}

# Lint the SOP library on its own.
sca-sops:
    {{sca_python}} sops
