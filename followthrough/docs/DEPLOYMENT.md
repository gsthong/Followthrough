# FOLLOWTHROUGH deployment runbook — local verified, public not deployed

## Verified local topology
PostgreSQL16 + API + durable extraction worker + Trello sink + Next.js web. Root product commands now use followthrough/, not BEFORE. `docker compose up -d --wait` from followthrough starts services; API8100/web3100/DB5544 bind127.0.0.1 only. No public internet access claimed.

Worker/sink are not HTTP services: inherited API healthcheck is explicitly disabled there. Initial container unhealthy result came from hitting nonexistent workerlocalhost:8100, not evidence queued work had failed. Recreated workers with correct configuration and actual five-event pipeline smoke verified processing. PostgreSQL volume retained; never `down -v` without explicit owner authorization.

## Read-only preflight
Run `cd followthrough/apps/api && uv run python -m app.preflight`. This queries only local configured database/migration and content-free queue counts, reports configuration presence, and sends zero external requests. `llm_connectivity`, integration success and public reachability remain NOT_TESTED even when keys/HTTPS are present. Nonzero exit means local DB/migrations not ready; zero exit does not certify live release. Never paste secrets into terminal output or chat.

## Operator preparation
1. Choose authorized container host with persistent Postgres and always-on worker processes. No free-tier/cost claims assumed. Owner must authorize any paid/public provisioning.
2. Configure strong database password, APP_SECRET>=32randomcharacters, HTTPS APP_BASE_URL/FRONTEND_URL and server-only BACKEND_URL; no credentials in browser/build/source. Local default localdev password is not a cloud configuration.
3. Configure real LLM_BASE_URL/LLM_MODEL/LLM_API_KEY and review provider privacy/retention/costs. Missing provider leaves manual tasks usable but custom AI capture unavailable; fixture replay is not completion of liveAI gate.
4. Set actual Slack signing secret/token and Trello sandbox key/token only for authorized apps. Private workspace creation and externalresource enrollment require operator grant; public demo cannot bind global credentials. See INTEGRATIONS.md.
5. Apply `python -m app.migrate` before traffic (Compose startup does this explicitly); migrations0001/0002/0003 serialize with Postgres advisory lock. Backup DB; no automatic raw-data deletion guarantee.
6. Build API+web from lockfiles, run API/worker/sink independently. Jobs/outbox persist through restarts. Worker process has polling and retry; alert on failed/reconciliation counts. Do not run durable work in ephemeral web functions.
7. Public edge: TLS, explicitoriginallowlist, content/body limits, per-client and per-workspace quotas. Process-local limits are not distributed protection. Ensure reverse proxy cannot spoof identity; documented uvicorn uses --no-proxy-headers.

## Acceptance before publishing URL
- Actual external browser reaches landing, creates isolated sample session, sends customtext with realAI, sees groundedproposal and sameUUIDlaterupdate.
- Real private tenant import works and demo cannot access privateIDs.
- RealSlack installed sandbox signed message/shortcut fastACK durablyqueues; idempotent retry/edit no duplicate.
- Trello actualsandbox create+update returnedcardURL, canonicalmarker/mapping; configuredDonepull completion withprovenance. No blindretry afteruncertainwrites; reconciliation operatorreview.
- Worker restart preserves pendingjob; outage errors retriable and no content/secretsinlogs.
- Inspect source/archive scan, dependency audit and access-control tests. Run `make test`, browser suite and `make smoke` on finaldeployedbuild.
- OnlythenaddverifiedpublicURL toREADME/userguide/pitch. Neveradvertiselocalhostasjudgeaccessible.

## Current explicit external blockers
No owner-provided live LLM/Slack/Trello/ASR settings, no cloud account/authorized public target. Public deployment, model inference and realconnector side effects NOT RUN. No automated recording without consent. Operator can continue localdevelopmentwithoutthosekeys; cannot truthfullymarkwholecontestP0completewithoutrealAI/publicURL.

## Rollback and incident handling
Revert to testedFOLLOWTHROUGHcommit/image (no force-reset userwork), pausechannels/sinks, revokeproviderkeys if exposed, preserve content-freecorrelationIDs. DBrestoration from owner-managedbackup, no promises deletion ofvendorrecords. BEFORE recovery branch archive/before is historical alternative, not a mixed activepipeline.
