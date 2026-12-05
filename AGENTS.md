# Google Documentation Agent Development Instructions

Read `README.md`, `docs/architecture.md`, and `docs/open-questions.md` before
changing the design or implementing behavior.

## Architecture boundaries

- This repository owns only Google Cloud Marketplace integration and GCP
  deployment components.
- The reusable Documentation Agent is a separate repository. Do not copy or
  import its Python package.
- Consume the Documentation Agent through its Helm chart, not through
  Google-specific Python code.
- The Marketplace Handler is a separate FastAPI service from the Documentation
  Agent.
- Implement and test `POST /dcr`, `POST /pubsub`, `GET /health`, and
  `GET /ready`.
- Validate Google `software_statement` JWTs and Google OIDC-protected Pub/Sub
  push requests.
- DCR must be idempotent per Google order and must persist encrypted client
  secrets.
- Use Cloud SQL PostgreSQL for staging and production state.
- Keep credentials in environment-backed secret configuration. Never commit
  secrets or log authorization tokens, JWTs, raw credentials, or client
  secrets.
- Do not include Redis, distributed rate limiting, the browser UI, ADK agent
  code, Insights MCP, or OpenShift-specific deployment components.

## Implementation practices

- Keep the handler focused on Marketplace DCR and procurement events.
- Add focused tests for JWT validation, Pub/Sub authentication, procurement
  state transitions, DCR idempotency, and encrypted secret retrieval.
- Use `uv` for Python commands.
- Keep changes within this repository.

