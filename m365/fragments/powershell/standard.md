# THE STANDARD

The `powershell-script-check` skill holds Microsoft's approved verbs, PowerShell's alias table and
the house rules below in their published words.

## Every file starts the same way

`Set-StrictMode -Version Latest` and an explicit `$ErrorActionPreference`. Strict mode turns a typo
in a variable name from a silent `$null` into an error.

## Naming

- **Approved verbs only**, from `Get-Verb`. Never invent one, never use an alias in a script.
- **Every exported noun carries the `{{cmdlet_prefix}}` prefix** (`Write-{{cmdlet_prefix}}Log`), so
  the module never collides with a built-in cmdlet or another module.
- Singular PascalCase nouns: `Get-{{cmdlet_prefix}}Module`, not `Get-{{cmdlet_prefix}}Modules`.

## Functions

- `[CmdletBinding()]` on every function.
- **Typed, validated parameters**, with `[ValidateSet]`, `[ValidateNotNullOrEmpty]` or
  `[ValidatePattern]` where the constraint is real. Validation fails at bind time; an `if` in the
  body fails later and worse.
- `SupportsShouldProcess` on anything that changes state, with the change gated on
  `$PSCmdlet.ShouldProcess(...)`.
- **Comment-based help on every exported function**: `.SYNOPSIS`, `.DESCRIPTION`, `.PARAMETER` for
  each parameter, and at least one `.EXAMPLE`.

## Output and logging

- **Emit objects, not text.** `Write-Host` cannot be captured or piped: never return data with it.
- Structured logging through the house logger, with the levels `TRACE`, `DEBUG`, `INFO`, `SUCCESS`,
  `WARN`, `ERROR`, `FATAL` and OpenTelemetry severity numbers, configured from
  `{{brand_short}}_LOG_LEVEL` and `{{brand_short}}_LOG_FORMAT`.
- Never log a secret, a token or a connection string.

## Errors

- `throw` and `-ErrorAction Stop` are terminating and can be caught; `Write-Error` alone is not.
- `try`/`catch`/`finally` around anything external, catching the specific exception where you can.
  Never an empty `catch`.
- **Fail fast on a missing dependency**, before doing any work.

## Secrets

Never a plaintext credential in a script, a parameter default or a committed file, and never
`ConvertTo-SecureString -AsPlainText` on a literal. Use SecretManagement, Key Vault or a CI secret,
and prefer a managed identity or OIDC over any secret at all.

The organisation's own PowerShell standards, where you can read them, outrank this one. Cite the
document and say where the two differ.
