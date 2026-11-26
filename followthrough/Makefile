.PHONY: install db migrate dev test build smoke seed
install:
	cd apps/api && uv sync --python 3.12
	cd apps/web && npm ci

db:
	docker compose up -d --wait db

migrate:
	cd apps/api && uv run python -m app.migrate

dev: db
	python3 scripts/dev.py

test:
	cd apps/api && uv run pytest -q
	cd apps/api && uv run ruff check app tests
	cd apps/web && npm run typecheck

build:
	cd apps/web && npm run build

smoke:
	python3 scripts/smoke.py

seed:
	@printf 'Create an isolated synthetic workspace via POST /v1/sessions/demo or the web Start demo button; no shared private seed.\n'
