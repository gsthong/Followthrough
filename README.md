# FOLLOWTHROUGH

**Từ hội thoại đến thực thi. Một cam kết, một định danh, nhiều nguồn.**

Active product is **FOLLOWTHROUGH**, not the old BEFORE anti-fraud pipeline. Detailed setup, architecture, actual capabilities and limitations: [FOLLOWTHROUGH README](followthrough/README.md). Current evidence: [PROJECT_STATE](followthrough/docs/PROJECT_STATE.md), [TEST_REPORT](followthrough/docs/TEST_REPORT.md), [integration runbook](followthrough/docs/INTEGRATIONS.md).

## Run current product

```sh
cd followthrough
docker compose build api web
docker compose up -d --wait
```

Local hub: **http://127.0.0.1:3100**. API/OpenAPI: **http://127.0.0.1:8100/docs**. PostgreSQL, API, durable extraction worker, Trello sink and web share one canonical database/pipeline.

Public test deployment: **https://followthrough.3-107-40-202.sslip.io** (release `a84498d`, verified 2026-12-03; later feature checkpoint `45e1a40` is merged but not deployed). Five-minute judge flow and exact verified IDs: [DEMO](followthrough/docs/DEMO.md).

Root commands now target FOLLOWTHROUGH:

```sh
make install
make db
make migrate
make dev
make test
make smoke
make benchmark
make package
```

## Truthful operating modes
- Manual task CRUD/review/undo and isolated sample workspace work without external accounts.
- Exact fictional lifecycle scenarios are **DEMO_FIXTURE**, not live AI.
- Custom conversation AI needs owner-configured LLM_BASE_URL/LLM_MODEL/LLM_API_KEY; missing configuration is reported, never replaced with fake success.
- Slack signed events/shortcuts and Trello adapters share the canonical service. Tests with fake HTTP are not proof of installed/live Slack/Trello. Owner credentials, consent and operator resource grant required for external actions.
- Audio ASR, live meeting capture and public cloud availability are not claimed without actual configuration/verification.

## Recovery and repository layout
New code: `followthrough/apps/api`, `followthrough/apps/web`, `followthrough/connectors`. Authoritative supplied spec: `followthrough/docs/MASTER_SPECIFICATION.md`. BEFORE recoverable at Git branch **archive/before**, commit **c684bd5**. Legacy root backend/frontend/data/evaluation/submission remain historical only and are not used by current commands or included in FOLLOWTHROUGH source release. No force reset or deletion of previous history.

Current private remote exists; rebuilding locally does not imply newly authorized public publication or cloud deployment. Secrets/recordings/private user data must never be committed. See active product README for dependency licenses, DeepSeek Harness coding assistance and external model/provider disclosure.
