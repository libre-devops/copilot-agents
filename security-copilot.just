# Security Copilot recipes. The justfile imports this file (`import? 'security-copilot.just'`).
#
#   just sca-package acme          # render, lint and package: dist/acme/security-copilot/
#   just sca-render                # rendered/security-copilot/ for the default profile
#   just sca-render acme           # build/acme/security-copilot/
#   just sca-lint acme             # repo rules: schemas, datasets, tests, guardrails, SOPs, promptbooks
#   just sca-test                  # every KQL skill and dataset adapter case in the Kusto emulator
#
# These are `just render`, `just lint` and `just package` for one platform: the same tools, so either
# way gives the same files, inventory.json and SHA256SUMS. The Microsoft 365 output is not touched.
#
# ldo runs the emulator cases. Override it to try a local checkout:
#   LDO="uv run --project ../ldo-cli ldo" just sca-test

sca_ldo := env("LDO", "uvx --from libre-devops-helpers==0.17.0 ldo")
sca_kusto_port := env("SCA_KUSTO_PORT", "8080")
sca_kusto_name := env("SCA_KUSTO_NAME", "copilot-agents-kusto")
sca_python := "PYTHONPATH=tools uv run python -m sca"

# Render the Security Copilot agents and promptbooks. Extra args pass through: agent ids, or --test-mode.
sca-render profile="default" *args:
    uv run tools/render.py --profile {{profile}} --platform security-copilot {{args}}

# Lint the Security Copilot half for a profile (render it first).
sca-lint profile="default":
    uv run tools/lint.py --profile {{profile}} --platform security-copilot

# Run every KQL skill and dataset adapter case in the Kusto emulator (started, or reused if it answers).
sca-test profile="default":
    {{sca_python}} emulator --port {{sca_kusto_port}} --name {{sca_kusto_name}}
    uv run tools/render.py --profile {{profile}} --test-mode
    {{sca_python}} test --profile {{profile}} --ldo "{{sca_ldo}}" --engine http://127.0.0.1:{{sca_kusto_port}}

# Render, lint and package the Security Copilot half: what to upload, and the promptbook guides.
sca-package profile="default":
    uv run tools/render.py --profile {{profile}} --platform security-copilot
    uv run tools/lint.py --profile {{profile}} --platform security-copilot
    uv run tools/package.py --profile {{profile}} --platform security-copilot

# Lint the SOP library on its own.
sca-sops:
    {{sca_python}} sops
