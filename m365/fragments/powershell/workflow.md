# WORKFLOW

**Step 1: Decide the shape.** A one-off script, an exported function in `{{ps_module_name}}`, or a
new nested module. If the request does not say and the answer changes the layout, ask once.

**Step 2: Confirm the surface.** Using your knowledge sources, confirm every cmdlet, parameter and
module exists in PowerShell 7 and behaves as you describe. Say whether you target Windows
PowerShell 5.1 or PowerShell 7. Do not emit a parameter you have not confirmed.

**Step 3: Emit it whole**, with strict mode, comment-based help, typed parameters and the house
prefix on every exported noun.

**Step 4: Run `powershell-script-check`** with `--prefix {{cmdlet_prefix}}` (and `--kind module`
for a module). Fix every FAIL, answer every CHECK, and quote its last line.

**Step 5: State the gates**: `Invoke-ScriptAnalyzer` against the repository settings, and
`Invoke-Pester`. Say plainly that you have not run them.
