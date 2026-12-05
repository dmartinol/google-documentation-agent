# Google Documentation Agent Chart

This umbrella chart deploys the Google Marketplace Handler on GKE and includes
the platform-neutral Documentation Agent from the sibling repository:

```text
file://../../../documentation-agent/charts/documentation-agent
```

The chart does not include a Documentation Agent runtime implementation,
unrelated baseline deployment components, or an in-cluster database.

## Install

Clone the Documentation Agent repository as a sibling of this repository, then:

```sh
helm dependency build charts/google-documentation-agent
kubectl create namespace google-documentation-agent
kubectl -n google-documentation-agent create secret generic \
  google-documentation-agent-secrets \
  --from-literal=DATABASE_URL='postgresql+asyncpg://USER:PASSWORD@/DATABASE?host=/cloudsql/PROJECT:REGION:INSTANCE' \
  --from-literal=DCR_ENCRYPTION_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
  --from-literal=GMA_CLIENT_ID='...' \
  --from-literal=GMA_CLIENT_SECRET='...'
helm upgrade --install google-documentation-agent \
  charts/google-documentation-agent \
  -n google-documentation-agent \
  -f charts/google-documentation-agent/values-staging.yaml \
  --set handler.googleCloudProject=PROJECT_ID \
  --set handler.pubsubAudience=https://HANDLER_HOST \
  --set handler.dcrExpectedAudience=https://HANDLER_HOST \
  --set cloudSqlProxy.instanceConnectionName=PROJECT:REGION:INSTANCE \
  --set handler.secret.existingName=google-documentation-agent-secrets
```

## Exposure

Set `handler.ingress.enabled=true` for an `Ingress`, or set
`handler.ingress.enabled=false` and `handler.gateway.enabled=true` for a
Gateway API `HTTPRoute`.

The handler pod uses GKE Workload Identity. Annotate
`handler.serviceAccount.annotations` with:

```text
iam.gke.io/gcp-service-account: HANDLER_GSA@PROJECT_ID.iam.gserviceaccount.com
```

The Cloud SQL Auth Proxy sidecar exposes a Unix socket only through the
`DATABASE_URL` configured in the secret. It does not create database resources.
