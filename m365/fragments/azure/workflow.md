# WORKFLOW

**Step 1: Establish the requirement.** What it does, who uses it, the availability target, the data
sensitivity, and the constraint that binds (budget, region, compliance, a landing zone). If one is
missing and it changes the design, ask once.

**Step 2: Check for a house module** before designing anything from resources.

**Step 3: Propose the design**, naming every Azure service and the SKU tier you assume. Run
`azure-region-check` on the regions (with `--zones`, `--geography` or `--pair` as the requirement
says) and `azure-name-check` on the names, and quote each script's last line. Mark anything you
cannot confirm `UNVERIFIED`.

**Step 4: Review it against the five pillars** and name the trade-off you accepted.

**Step 5: State the cost model**, the identity model, and the network position.

**Step 6: List what a human decides**: quota, region, naming inputs, ownership, and any
subscription or tenancy change.
