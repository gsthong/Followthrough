# Plugin-first workflow: product handoff

Docs-only PR requested by owner. No application code, infrastructure or credentials changed. Stacked on release PR #5; does not claim implementation below is complete.

## Product decision
FOLLOWTHROUGH is an automation/plugin layer inside existing communication and task tools, not a replacement task manager. Slack/Discord/Telegram are primary interaction surfaces. Canonical engine, DB, memory and workers remain unchanged.

Public website becomes product landing: workflow explanation, truthful demo video, supported/verified platforms, installation instructions, permissions/privacy and working install CTAs only when onboarding exists.

Existing Hub becomes optional **Control Center** for leads/operators: connections, identity mapping, policy, workflow graph, source→proposal→task→sync trace, exceptional review, failed jobs/reconciliation and audit. Normal users must not need this GUI for routine capture/update/review.

## Follow-up work (NOT implemented in this PR)
- [ ] Native messenger onboarding with scoped, explicit channel/project/user authorization.
- [ ] Ordinary conversation → contextual commitment operation → same canonical task.
- [ ] In-thread processing acknowledgement and result: what changed, why, destination link, version.
- [ ] Native accept/reject/clarify/view/undo for routine operations; GUI only for deeper exceptions.
- [ ] Meeting minutes and confirmed assignments returned to originating channel, pending items separate.
- [ ] Task-system changes synchronized back with provenance; unknown remote outcome remains reconciliation.
- [ ] Public landing separate from authenticated Control Center; no forced demo task board on marketing entry.
- [ ] Demo starts in messenger, shows destination update, then optional Control Center explains history/graph.

## Acceptance
A member can assign work, revise requirements, review routine proposals and see outcomes without leaving the tools already used. One commitment keeps one UUID across sources. Confirmed task/owner/deadline and source evidence stay distinct from guesses/drafts. No mark-complete merely for generating a plan.

## Scope/ownership proposal
1. Integration owner: native messenger interactions + feedback + actual sandbox evidence.
2. Frontend owner: landing/install UX + operator Control Center separation.
3. Domain owner: reuse canonical memory/mutation/output, only fix observed blockers; no large refactor.
4. Release owner: installed live workflow tests, honest capability matrix/video, deployment checks.

## Current verified ceiling
Live custom LLM/ASR and local lifecycle tested; connector contracts/bridge tests are not live installation. Slack/Discord/Telegram/Trello credentials not supplied at last check. Discord native review is incomplete. AWS serves an older build; latest SSH blocked after source-IP change. No working OAuth/install CTA, native workflow or cloud-independent provider is invented by this document.

## Review / merge
Review positioning and acceptance only. No feature tests run: docs-only. Existing stacked PRs #2–#5 retain their own gates; merging this document does not complete those gates. No code work until owner requests continuation.
