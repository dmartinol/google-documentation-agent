# Google Documentation Agent

`google-documentation-agent` owns the Google Cloud Marketplace Handler and the
GCP-specific Helm wrapper for the platform-neutral Documentation Agent.

## Responsibilities

- Google Marketplace Dynamic Client Registration.
- Google OIDC-protected Pub/Sub procurement events.
- Procurement account and entitlement state.
- Cloud SQL PostgreSQL persistence.
- GKE Workload Identity and Cloud SQL connectivity.
- Helm composition around the `documentation-agent` chart.

This repository intentionally does not own the Documentation Agent runtime.

## Development

```sh
uv sync --frozen
make ci
```

The local Helm chart expects the sibling repository
`../documentation-agent` to contain
`charts/documentation-agent`.

