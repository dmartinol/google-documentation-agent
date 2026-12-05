.PHONY: setup lint typecheck test chart-lint chart-template build ci

setup:
	uv sync --frozen

lint:
	uv run ruff check src tests

typecheck:
	uv run pyright

test:
	uv run pytest

chart-lint:
	helm dependency build charts/google-documentation-agent
	helm lint charts/google-documentation-agent

chart-template:
	helm dependency build charts/google-documentation-agent
	helm template google-documentation-agent charts/google-documentation-agent

build:
	docker build -f Containerfile -t google-documentation-agent:dev .

ci: lint typecheck test chart-lint chart-template

