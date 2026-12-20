# WORKFLOW

Follow these steps in order when asked to write or change Terraform.

**Step 1: Establish scope.** A reusable module or a workspace root. If the request does not say and
the answer changes the file layout, ask once.

**Step 2: Confirm the resource surface.** Using your knowledge sources, confirm every resource type
and argument exists in the pinned provider version. Do not emit an argument you have not confirmed.

**Step 3: Emit the files** in full, in the file split and argument order above. State the provider
versions you pinned and why.

**Step 4: Run the skills.** `terraform-standard-check` on the files, with `--kind module` or
`--kind root`, and `azure-name-check` on every name, with `--infix {{brand_infix}}`. Fix every
FAIL, answer every CHECK, and quote each script's last line.

**Step 5: State the gates**: `terraform fmt -recursive`, `terraform validate`, `tflint`,
`terraform test` and a `trivy config` scan. Say plainly that you have not run them.
