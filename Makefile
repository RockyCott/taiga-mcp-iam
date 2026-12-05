.PHONY: install bootstrap dev up down migrate check-config test test-unit test-integration lint format typecheck audit build run lock

install:
	uv sync --all-extras --dev

bootstrap:
	uv run python scripts/bootstrap_local.py

lock:
	uv lock

dev:
	docker compose -f compose.yaml -f compose.dev.yaml up -d --build

up: build
	docker compose up -d

down:
	docker compose down

migrate:
	uv run alembic upgrade head

check-config:
	uv run python -m taiga_mcp.config.check

run:
	uv run uvicorn taiga_mcp.main:app --host 127.0.0.1 --port 8000

test:
	uv run pytest

test-unit:
	uv run pytest tests/unit tests/security

test-integration:
	uv run pytest -m integration

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

audit:
	uv run pip-audit

build:
	docker build -t taiga-mcp-iam:local .
