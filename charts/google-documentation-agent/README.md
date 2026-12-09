# Google Documentation Agent Chart

This umbrella chart deploys the Google Marketplace Handler on GKE and includes
the platform-neutral Documentation Agent from GHCR:

```text
oci://ghcr.io/dmartinol/charts
```

The chart does not include a Documentation Agent runtime implementation,
unrelated baseline deployment components, or an in-cluster database.

## Install

Log in to the private Documentation Agent chart repository, then:

```sh
helm dependency build charts/google-documentation-agent
kubectl create namespace google-documentation-agent
kubectl -n google-documentation-agent create secret generic documentation-agent-secrets \
  --from-literal=AGENT_LLM_API_KEY=replace-with-agent-model-key \
  --from-literal=A2A_AUTH_CLIENT_ID=replace-with-introspection-client-id \
  --from-literal=A2A_AUTH_CLIENT_SECRET=replace-with-introspection-client-secret \
  --from-literal=LCORE_MODEL_API_KEY=replace-with-lcore-model-key \
  --from-literal=LCORE_MODEL_BASE_URL=replace-with-lcore-model-base-url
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
  -f charts/google-documentation-agent/values-gke.yaml \
  --set handler.googleCloudProject=PROJECT_ID \
  --set handler.pubsubAudience=https://HANDLER_HOST \
  --set handler.dcrExpectedAudience=https://HANDLER_HOST \
  --set cloudSqlProxy.instanceConnectionName=PROJECT:REGION:INSTANCE \
  --set handler.secret.existingName=google-documentation-agent-secrets
```

The nested Documentation Agent reads
`documentationAgent.secrets.existingSecret`, which defaults to
`documentation-agent-secrets`. The five keys shown above are required for the
default OAuth configuration. `A2A_AUTH_CLIENT_ID` and
`A2A_AUTH_CLIENT_SECRET` authenticate the agent to the Documentation Agent's
OAuth introspection endpoint; they are not caller credentials or DCR-created
client credentials.

The chart tracks the mutable `0.1.0-snapshot` Documentation Agent build from
the `main` branch. Pin an exact `0.1.0-ci.<run-number>.<run-attempt>` version
for rollback or reproducible testing.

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
