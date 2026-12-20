# Libre DevOps Copilot agents task runner. Run `just` to list recipes.
#
# Everything here runs offline except the recipes that download (update-schema, update-knowledge,
# schema-drift, and the first run of actionlint and secret-scan, which fetch a pinned release and
# check its sha256). `uv` resolves the Python dependencies from the PEP 723 headers in tools/*.py.
#
# Most recipes take a PROFILE as their first argument, defaulting to `default`:
#
#   just package                 # the Libre DevOps agents, into dist/default/
#   just package example         # the same agents under the example profile, into dist/example/
#
# Install just with either:
#   brew install just
#   uv tool add rust-just     # then call recipes as: uv run just <recipe>
#
# Shebang recipes run from the system temp folder. If it is mounted noexec they fail with
# "Permission denied (os error 13)": mkdir -p .cache/just and set JUST_TEMPDIR="$PWD/.cache/just".
# There is no `set tempdir`, because just refuses to run when that folder is missing.

# The Security Copilot recipes (sca-render, sca-lint, sca-test, sca-package), when this checkout has
# the Security Copilot tooling.
import? 'security-copilot.just'

actionlint_version := "1.7.12"
actionlint_sha256 := "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"
gitleaks_version := "8.30.1"
gitleaks_sha256 := "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
skill_tests := if path_exists("m365/skills") == "true" { "m365/skills" } else { "" }

# List available recipes.
default:
    just --list

# Everything from a fresh clone to a build guide you can paste from: knowledge packs, a profile if
# you name one, render, lint, then the exact paths and the URL to open.
#
#   just quickstart          # the Libre DevOps agents
#   just quickstart acme     # your own profile, asking for your values on the way through
quickstart profile="default":
    uv run tools/quickstart.py {{profile}}

# Render both platforms into rendered/ (default profile) or build/<profile>/. Extra args pass
# through, for example: just render default terraform-author --platform m365
render profile="default" *args:
    uv run tools/render.py --profile {{profile}} {{args}}

# Lint a rendered tree: vendored schemas as Draft 7, skills, store text policy, house rules.
lint profile="default" *args:
    uv run tools/lint.py --profile {{profile}} {{args}}

# Regenerate the app package icons in the profile's brand colour.
icons profile="default":
    uv run tools/make_icons.py --profile {{profile}}

# Render, lint and package a profile into dist/<profile>/, with SHA256SUMS.
package profile="default":
    uv run tools/render.py --profile {{profile}}
    uv run tools/lint.py --profile {{profile}}
    uv run tools/package.py --profile {{profile}}

# The offline gate for the default profile: the drift gate (render --check) then lint.
validate:
    uv run tools/render.py --check
    uv run tools/lint.py

# pytest for the tools and for every skill's scripts. No network.
test *args:
    uv run pytest tests {{skill_tests}} {{args}}

# Render and lint any other profile. --check does not apply: rendered/ belongs to the default
# profile, and everything else renders into gitignored build/.
check profile:
    uv run tools/render.py --profile {{profile}}
    uv run tools/lint.py --profile {{profile}}

# List the profiles this checkout can build.
profiles:
    @for f in profiles/*.yaml; do n=$(basename "$f" .yaml); printf '  %-24s %s\n' "$n" "$(grep -m1 'brand_name:' "$f" | cut -d: -f2- | xargs)"; done

# The profiles whose Microsoft 365 packages are for many organisations (m365.mode: store), one per
# line. CI runs the store validation on these only.
store-profiles:
    @uv run python -c 'import sys; sys.path.insert(0, "tools"); import common; print(*(n for n in common.profile_names() if common.load_profile(n)["m365"]["mode"] == common.STORE), sep="\n")'

# Create a profile. Asks for each value with a sensible default: press Enter to accept.
# The new file is gitignored, so an internal profile cannot reach a public repository by accident.
new-profile name:
    uv run tools/new_profile.py {{name}}

# Same, but take every default without asking. Useful in a script.
new-profile-quick name:
    uv run tools/new_profile.py {{name}} --defaults

# Rebrand the whole repository for a fork: README, docs, licence, profiles, agent READMEs, and the
# Security Copilot names. Meant for just after you fork. Do NOT run it once agents from this checkout
# are installed: it issues a new app id namespace and changes agent names, and installed agents do
# not follow.
rebrand *args:
    uv run tools/rebrand.py {{args}}

# Rebrand a scratch copy of this checkout with fixed values, then run the gate there. Proves a fork
# can rebrand and still pass. Your checkout is not touched.
rebrand-check:
    #!/usr/bin/env bash
    set -euo pipefail
    scratch="$(mktemp -d)"
    trap 'rm -rf "$scratch"' EXIT
    # Files deleted but not yet staged are still listed, so copy only what exists.
    git ls-files -co --exclude-standard -z \
      | while IFS= read -r -d '' f; do [ -f "$f" ] && printf '%s\0' "$f"; done \
      | xargs -0 cp --parents -t "$scratch"
    cd "$scratch"
    git init -q
    uv run --project "{{justfile_directory()}}" tools/rebrand.py --force --no-render \
      --org "Acme Corp" --slug acme-corp --domain acme.example --short ACME --infix acm \
      --prefix AcmeCorp --product "Security Agents" --author "Acme Corp" --email security@acme.example
    uv run --project "{{justfile_directory()}}" tools/render.py
    uv run --project "{{justfile_directory()}}" tools/render.py --check
    uv run --project "{{justfile_directory()}}" tools/lint.py

# Rebrand the shipped standards into m365/knowledge/local/ using a profile's branding.
localise-knowledge *args:
    uv run tools/localise_knowledge.py {{args}}

# Refresh the knowledge packs agents upload into Agent Builder, from m365/knowledge/sources.yaml.
# Frozen copies stay as they are; current Learn pages go to the gitignored m365/knowledge/local/.
update-knowledge:
    uv run tools/fetch_knowledge.py

# Refresh the vendored Microsoft schemas and their hashes, then re-lint against them.
update-schema:
    uv run tools/update_schema.py
    uv run tools/lint.py --platform m365

# Advisory: compare the vendored Microsoft schemas with the published ones.
schema-drift:
    uv run tools/update_schema.py --check

# Lint the GitHub workflows with a pinned actionlint release (Linux x86_64), checked by sha256.
actionlint:
    #!/usr/bin/env bash
    set -euo pipefail
    dir=".cache/tools"
    bin="$dir/actionlint-{{actionlint_version}}"
    if [ ! -x "$bin" ]; then
      mkdir -p "$dir"
      tarball="actionlint_{{actionlint_version}}_linux_amd64.tar.gz"
      curl -fsSL -o "$dir/$tarball" \
        "https://github.com/rhysd/actionlint/releases/download/v{{actionlint_version}}/$tarball"
      echo "{{actionlint_sha256}}  $dir/$tarball" | sha256sum -c -
      tar -xzf "$dir/$tarball" -C "$dir" actionlint
      mv "$dir/actionlint" "$bin"
      rm "$dir/$tarball"
    fi
    "$bin" -color

# Scan the git history for secrets with a pinned gitleaks release (Linux x86_64), checked by sha256.
secret-scan:
    #!/usr/bin/env bash
    set -euo pipefail
    dir=".cache/tools"
    bin="$dir/gitleaks-{{gitleaks_version}}"
    if [ ! -x "$bin" ]; then
      mkdir -p "$dir"
      tarball="gitleaks_{{gitleaks_version}}_linux_x64.tar.gz"
      curl -fsSL -o "$dir/$tarball" \
        "https://github.com/gitleaks/gitleaks/releases/download/v{{gitleaks_version}}/$tarball"
      echo "{{gitleaks_sha256}}  $dir/$tarball" | sha256sum -c -
      tar -xzf "$dir/$tarball" -C "$dir" gitleaks
      mv "$dir/gitleaks" "$bin"
      rm "$dir/$tarball"
    fi
    "$bin" git --redact --no-banner .

# Print the release notes for a version from CHANGELOG.md, as the release workflow does.
release-notes version:
    uv run tools/release_notes.py {{version}}

# Remove build output and downloaded tools. rendered/ is committed, so it is left alone.
clean:
    rm -rf dist build .cache
