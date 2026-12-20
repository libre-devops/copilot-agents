# The instruction budget

Declarative agent schema 1.9 caps `instructions` at **8,000 characters**. That cap is the single
constraint that shapes this repository.

## Why you cannot route around it

The obvious workaround is to put the long-form standard in a SharePoint document or another
knowledge source and tell the agent to follow it. Microsoft's own guidance says not to, and the
reasoning is not stylistic:

> Don't store or offload declarative agent instructions in SharePoint documents (or any other
> knowledge source) to work around the 8,000-character instruction limit. Knowledge source content
> is not trusted maker-authored instruction content and is subject to cross-prompt injection
> attacks (XPIA) classifiers: directive-like language can be blocked, truncated, or sanitized at
> runtime, causing unpredictable agent behavior.
>
> [Write effective instructions for declarative agents](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/declarative-agent-instructions), checked 2026-08-23

Three consequences follow, and they are the reason for the split in this repo:

1. **Instructions carry behaviour.** Rules, workflow, output contract, refusals. Maker-authored,
   version controlled, budget enforced.
2. **Knowledge carries facts.** Schemas, reference documentation, connector lists. Grounding for
   claims, never a source of directives.
3. **Anyone with edit access to a knowledge document could otherwise change agent behaviour at
   runtime**, bypassing this repository's review entirely. Keeping directives out of knowledge
   keeps the manifest the only place behaviour is defined.

## How the budget is enforced

`tools/render.py` concatenates the fragments listed in an agent's `agent.yaml`, measures the
result, and **fails the build** if it exceeds 8,000 characters. It never truncates, because a
silently truncated instruction set is an agent whose output contract has quietly vanished.

Every render prints the spend (default profile, 20 December 2026):

```
  agent-reviewer: instructions 5720/8000 (71%), 3 skill(s), tier none, 29 files
  audit-evidence: instructions 4948/8000 (61%), 2 skill(s), tier none, 19 files
  azure-infra-consultant: instructions 7537/8000 (94%), 0 skill(s), tier none, 11 files
  detection-rule-author: instructions 6707/8000 (83%), 3 skill(s), tier none, 46 files
  incident-explainer: instructions 5589/8000 (69%), 3 skill(s), tier none, 37 files
  kql-hunt-author: instructions 7587/8000 (94%), 3 skill(s), tier none, 36 files
  logic-app-author: instructions 7577/8000 (94%), 0 skill(s), tier none, 12 files
  mde-exclusion-reviewer: instructions 7612/8000 (95%), 0 skill(s), tier none, 10 files
  powershell-author: instructions 7283/8000 (91%), 0 skill(s), tier none, 6 files
  security-helper: instructions 3894/8000 (48%), 3 skill(s), tier none, 29 files
  terraform-author: instructions 7359/8000 (91%), 0 skill(s), tier none, 9 files
```

`tools/lint.py` warns at 7,200 characters (90 percent), so a change that eats the last of the
headroom is visible in review before the next change fails the build.

## Spending it well

The shared fragments come to about 3,000 characters. The five engineering agents sit between 91 and
95 percent, because their rules live in instructions. The security agents sit between 48 and 94
percent: their reference facts and checks live in skills, which sit outside `instructions` and
have their own limits (see [platform-notes.md](platform-notes.md)). When you run out:

- **Move a check into a skill.** A list the agent compares against, or a check a script can run,
  belongs in a skill's `references/` or `scripts/`. The instruction keeps one line saying when to
  call it.
- **Cut prose before you cut rules.** Microsoft's guidance is to focus on what the agent should do
  rather than what to avoid, so a rule phrased as a positive instruction is usually shorter.
- **Move a fact to knowledge.** "Confirm the argument exists" is behaviour and belongs in
  instructions. The list of arguments is a fact and belongs in a knowledge source.
- **Split the agent.** Two focused agents each with 8,000 characters beat one agent trying to be
  both. The `worker_agents` property exists for exactly this, though note it is in preview.
- **Drop a shared fragment only on its merits, never for budget.** `agent-reviewer` omits
  `shared/literal-execution.md` because a header saying "never infer intent" fights an agent whose
  job is judging a design. That is a design argument that happens to save space,
  not the other way round. Never drop `grounding.md`, which is what stops the agent inventing
  provider arguments.
