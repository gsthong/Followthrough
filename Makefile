.PHONY: install dev test build evaluate smoke package

install:
	cd backend && uv sync --python 3.12
	cd frontend && npm ci

dev:
	python3 scripts/dev.py

test:
	python3 -m unittest discover -s scripts -p 'test_*.py' -v
	cd backend && uv run pytest -q
	cd backend && uv run ruff check app tests
	cd frontend && npm run typecheck

build:
	cd frontend && npm run build

evaluate:
	cd backend && uv run python ../scripts/evaluate.py

smoke:
	python3 scripts/smoke.py

package:
	python3 scripts/package_submission.py
