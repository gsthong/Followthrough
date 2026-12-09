## Summary

Describe what changed and why.

## Component(s)

- [ ] `followthrough/apps/api/` (Backend / AI Engine / Worker)
- [ ] `followthrough/apps/web/` (Frontend / UI)
- [ ] `followthrough/connectors/` (Integrations)
- [ ] `followthrough/asr/` or Docker OSS stack
- [ ] Docs / Evaluation / CI

## Verification

- [ ] `uv run ruff check app tests` passes in `followthrough/apps/api`
- [ ] `uv run pytest -q` passes in `followthrough/apps/api` (and `TEST_DATABASE_URL` Postgres suite if DB/worker touched)
- [ ] `uv run --directory followthrough/connectors --group dev pytest -q` passes
- [ ] `cd followthrough/apps/web && npm run typecheck && npm run build` passes
- [ ] No `.env`, `.cache/`, API keys, or private transcripts/audio included
