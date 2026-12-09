# Google Documentation Agent

This repository owns the Google Cloud Marketplace Handler and the GKE wrapper
for the platform-neutral Documentation Agent. It does not contain the reusable
Documentation Agent runtime.

See [ADR 0001](docs/adr/0001-gke-deployment.md) for the decision to use GKE
rather than Agent Runtime.

## Handler API

- `POST /dcr` validates a Google `software_statement`, checks procurement
  account/order state, creates a GMA OAuth client, and returns stable credentials.
- `POST /pubsub` verifies a Google-signed OIDC push token and records
  Marketplace procurement state transitions.
- `GET /health` reports process liveness.
- `GET /ready` reports Cloud SQL connectivity.

DCR is idempotent by Google order. Client secrets are encrypted at rest with
Fernet and are never logged. Staging and production use Cloud SQL PostgreSQL.

## Development

```sh
uv sync --frozen
uv run pytest
uv run ruff check
uv run pyright
```

## GCP and staging

Provision the supporting GCP resources with:

```sh
PROJECT_ID=my-project REGION=us-central1 scripts/setup-gcp.sh
```

The script provisions GKE Workload Identity, Cloud SQL PostgreSQL, Secret
Manager references, and an optional Pub/Sub push subscription. It does not
install the application.

After creating the required non-database Secret Manager values and obtaining a
GKE cluster, install staging with:

```sh
PROJECT_ID=my-project HANDLER_HOST=handler.example.com \
MARKETPLACE_PRODUCT=my-product scripts/install-staging.sh
```

The Helm chart consumes the platform-neutral Documentation Agent chart from
GHCR as an OCI dependency. It deploys only the Google handler in this
repository.

The staging installer creates the `documentation-agent-secrets` Kubernetes
Secret from these additional Secret Manager values:

- `google-documentation-agent-agent-llm-api-key`
- `google-documentation-agent-a2a-auth-client-id`
- `google-documentation-agent-a2a-auth-client-secret`
- `google-documentation-agent-lcore-model-api-key`
- `google-documentation-agent-lcore-model-base-url`

The A2A client values identify the Documentation Agent's confidential
introspection client. They are not caller credentials and are not clients
created by the Google Marketplace DCR flow.

Authenticate to the private chart before building the chart:

```sh
helm registry login ghcr.io --username dmartinol
```

CI uses the `GHCR_CHART_TOKEN` repository secret. It must contain a token with
`read:packages` access to the Documentation Agent chart.

GKE-specific settings are isolated in
`charts/google-documentation-agent/values-gke.yaml`.

## Secrets

Create environment-backed secrets outside Git. The handler requires:

- `DATABASE_URL`
- `DCR_ENCRYPTION_KEY`
- `GMA_CLIENT_ID`
- `GMA_CLIENT_SECRET`

See `charts/google-documentation-agent/secrets.yaml.example` for the Kubernetes
shape. Never place real credentials in values files.
