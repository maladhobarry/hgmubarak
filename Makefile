.PHONY: setup db migrate seed taux plateforme dev api web check check-api check-web format

API_PORT ?= 8010
HGM_DATABASE_URL ?= postgresql+psycopg://hgm:hgm@localhost:5432/hgm
export HGM_DATABASE_URL

API = cd apps/api &&
WEB = cd apps/web &&

setup:
	$(API) uv sync --frozen
	$(WEB) pnpm install --frozen-lockfile

db:
	docker compose up -d db

migrate:
	$(API) uv run alembic upgrade head

seed:
	$(API) uv run python -m hgmubarak_api.seed

taux:
	$(API) uv run python -m hgmubarak_api.rates

plateforme:
	$(API) uv run python -m hgmubarak_api.create_admin

api:
	$(API) uv run uvicorn hgmubarak_api.main:app --reload --port $(API_PORT) --no-access-log

web:
	$(WEB) VITE_API_URL=http://localhost:$(API_PORT) pnpm dev

dev:
	$(MAKE) -j2 api web

format:
	$(API) uv run ruff format .
	$(API) uv run ruff check --fix .

check: check-api check-web

check-api:
	$(API) uv run ruff format --check .
	$(API) uv run ruff check .
	$(API) uv run mypy
	$(API) uv run pytest

check-web:
	$(WEB) pnpm lint
	$(WEB) pnpm typecheck
	$(WEB) pnpm test
	$(WEB) pnpm build
