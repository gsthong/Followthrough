# Active product: FOLLOWTHROUGH

Active checkpoint: [FOLLOWTHROUGH checkpoint](../followthrough/docs/PROJECT_STATE.md). Active contract/spec: followthrough/docs/IMPLEMENTATION_CONTRACT.md and MASTER_SPECIFICATION.md.

Current merged checkpoint `bb9ebde` on `followthrough` and `master`; PR #16 was merged at `69a21cf` and `master` fast-forwarded, with docs/evidence follow-ups through `bb9ebde`. Public test deployment: https://followthrough.3-107-40-202.sslip.io (release `a84498d`; verified 2026-12-03). Judge flow and known limits: [DEMO](../followthrough/docs/DEMO.md). BEFORE recoverable on archive/before at c684bd5; legacy backend/frontend/docs/data are BEFORE only, not the active FOLLOWTHROUGH application or test evidence. No old pipeline reused for commitment extraction. Do not report BEFORE tests as FOLLOWTHROUGH results.

FOLLOWTHROUGH code: followthrough/apps/api, followthrough/apps/web, followthrough/connectors. One shared canonical Postgres DB, event/jobs/outbox pipeline and review/mutation engine for web+Slack+Trello. See active checkpoint for actual milestones, running URLs and blockers.
