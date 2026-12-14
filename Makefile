.PHONY: install lint format typecheck security test test-cov test-live eval run playground a2a docker-build docker-up tf-validate clean

install:
	uv sync --dev

lint:
	uv run ruff check app mcp_server tests
	uv run ruff format --check app mcp_server tests

format:
	uv run ruff format app mcp_server tests
	uv run ruff check --fix app mcp_server tests

typecheck:
	uv run mypy app mcp_server

security:
	uv run bandit -r app mcp_server -ll

test:
	uv run pytest -v -m "not live"

test-cov:
	uv run pytest -v -m "not live" --cov=app --cov=mcp_server --cov-report=term-missing --cov-report=xml

test-live:
	RUN_LIVE_TESTS=1 uv run pytest -v -m live

eval-offline:
	uv run pytest -v tests/eval/test_deterministic_evaluators.py

eval:
	uv run adk eval app tests/eval/evalsets/greenroute_core.evalset.json --config_file_path=tests/eval/test_config.json --print_detailed_results

run:
	uv run uvicorn app.fast_api_app:app --host 0.0.0.0 --port 8080 --reload

playground:
	uv run adk web . --port 8000

a2a:
	uv run uvicorn app.a2a_app:a2a_app --host 0.0.0.0 --port 8001

docker-build:
	docker build -t greenroute-agent:local .

docker-up:
	docker compose up --build

tf-validate:
	terraform fmt -check -recursive deployment/terraform
	cd deployment/terraform/single-project && terraform init -backend=false && terraform validate
	cd deployment/terraform/cicd && terraform init -backend=false && terraform validate

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml .coverage artifacts *.db
