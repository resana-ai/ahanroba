.PHONY: setup env dev down lint typecheck audit test test-web e2e e2e-web contract evals openapi build seed-demo media diagrams docs config-docs load models

CORE_URL ?= http://localhost:8090
API_URL ?= http://localhost:8000
WEB_URL ?= http://localhost:3000
MAILPIT_URL ?= http://localhost:8025

setup:
	uv sync
	pnpm install

env:
	uv run python scripts/dev_env.py

dev: .env models
	docker compose up --build

down:
	docker compose down

.env:
	uv run python scripts/dev_env.py

lint:
	uv run ruff check .
	uv run ruff format --check .
	pnpm format:check
	pnpm lint

typecheck:
	uv run mypy packages/py-common/src apps/api/src apps/search/src apps/import/src apps/agent/src platform/core/src
	pnpm typecheck

audit:
	scripts/scan_inputs.sh .scan
	trivy fs --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1 .

test:
	uv run pytest -m "not e2e and not eval"

test-web:
	pnpm --filter web test

e2e:
	uv run pytest tests/e2e -m e2e

e2e-web:
	pnpm --filter web e2e

contract:
	uv run pytest tests/e2e/test_contract.py -m e2e

evals:
	uv run pytest prompts/ahanroba/evals -m eval

openapi:
	uv run python -m ahanroba_api openapi contracts/openapi/ahanroba-api.json
	uv run python -m ahanroba_api events contracts/events
	pnpm --filter web api:types

build:
	docker buildx bake

seed-demo:
	PYTHONPATH=tests/e2e:tests/fixtures uv run python -m demo $(CORE_URL) $(API_URL) .demo.json

media:
	OIDC_ISSUER=$(CORE_URL) PUBLIC_URL=$(WEB_URL) pnpm --filter web exec playwright test --project=demo
	./docs/make-gifs.sh

diagrams:
	uv run --group docs python docs/diagrams/render.py

config-docs:
	uv run python scripts/config_docs.py

models: .env
	uv run python scripts/free_models.py --update .env

docs: diagrams media config-docs

load:
	MAILPIT_URL=$(MAILPIT_URL) PYTHONPATH=tests/e2e:tests/fixtures uv run python load/session.py $(CORE_URL) $(API_URL) .demo.json > .load-session.json
	k6 run -e API_URL=$(API_URL) -e SESSION=../.load-session.json load/ahanroba.js
