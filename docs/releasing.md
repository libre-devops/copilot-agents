# Releasing

A release is a tag. The release workflow rebuilds the packages, attests them and publishes them with
notes from `CHANGELOG.md`.

## Cut one

1. Set the version in `pyproject.toml`.
2. Date its section in `CHANGELOG.md`: `## [1.2.0] - 2027-01-15`. Keep the **Verified offline**
   and **Not verified** lists accurate for this release.
3. Check the notes come out as expected:

   ```bash
   uv run just release-notes 1.2.0
   ```

   It fails if the section is missing, still says Unreleased, or `pyproject.toml` disagrees.
4. Commit, then tag and push the tag:

   ```bash
   git tag -s v1.2.0 -m "v1.2.0"
   git push origin v1.2.0
   ```

The app manifest version in each profile (`package.version`) is separate from the release version:
bump it when an agent changes, so tenants see an update.

## What the workflow does

1. Runs the whole CI workflow as a gate.
2. Packages the `default` and `azure-soc-accelerator` profiles into `dist/`.
3. Zips each profile into `copilot-agents-<profile>-<version>.zip` and writes `SHA256SUMS` over the
   bundles.
4. Writes an SPDX SBOM (`copilot-agents.spdx.json`).
5. Attests build provenance for the bundles, and the SBOM against them, with GitHub artifact
   attestations. The provenance bundle is attached as `copilot-agents.provenance.sigstore.json`.
6. Creates a draft release with the CHANGELOG section as notes, attaches every asset, then
   publishes it. With immutable releases on, nothing can be changed after that.

Each bundle holds `dist/<profile>/` as `just package` writes it, with its own `SHA256SUMS`.

## Verify a release

```bash
sha256sum -c SHA256SUMS
gh attestation verify copilot-agents-default-1.2.0.zip --repo libre-devops/copilot-agents \
  --signer-workflow libre-devops/copilot-agents/.github/workflows/release.yml
```

Inside a bundle, `sha256sum -c SHA256SUMS` from the profile folder checks every package.

## Repository settings (owner, once)

- Turn on immutable releases.
- Turn on private vulnerability reporting (see [SECURITY.md](../SECURITY.md)).
- Artifact attestations work on public repositories on every plan; a private repository needs
  GitHub Enterprise Cloud.
