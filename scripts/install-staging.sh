#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CHART_DIR="${REPO_ROOT}/charts/google-documentation-agent"
SIBLING_CHART="${REPO_ROOT}/../documentation-agent/charts/documentation-agent"

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID}"
REGION="${REGION:-us-central1}"
CLUSTER_NAME="${CLUSTER_NAME:-google-documentation-agent}"
NAMESPACE="${NAMESPACE:-google-documentation-agent}"
RELEASE_NAME="${RELEASE_NAME:-google-documentation-agent}"
GSA_NAME="${GSA_NAME:-google-documentation-agent-handler}"
KSA_NAME="${KSA_NAME:-google-documentation-agent-handler}"
DB_INSTANCE_NAME="${DB_INSTANCE_NAME:-google-documentation-agent}"
DB_NAME="${DB_NAME:-marketplace_handler}"
DB_USER="${DB_USER:-marketplace_handler}"
HANDLER_HOST="${HANDLER_HOST:?Set HANDLER_HOST}"
MARKETPLACE_PRODUCT="${MARKETPLACE_PRODUCT:?Set MARKETPLACE_PRODUCT}"
DB_PASSWORD_SECRET="${DB_PASSWORD_SECRET:-google-documentation-agent-db-password}"
DCR_KEY_SECRET="${DCR_KEY_SECRET:-google-documentation-agent-dcr-key}"
GMA_CLIENT_ID_SECRET="${GMA_CLIENT_ID_SECRET:-google-documentation-agent-gma-client-id}"
GMA_CLIENT_SECRET_SECRET="${GMA_CLIENT_SECRET_SECRET:-google-documentation-agent-gma-client-secret}"
KUBERNETES_SECRET_NAME="${KUBERNETES_SECRET_NAME:-google-documentation-agent-secrets}"

[[ -f "${SIBLING_CHART}/Chart.yaml" ]] || {
  printf 'Missing sibling chart: %s\n' "${SIBLING_CHART}" >&2
  exit 1
}

gcloud container clusters get-credentials "${CLUSTER_NAME}" \
  --region "${REGION}" \
  --project "${PROJECT_ID}"
kubectl get namespace "${NAMESPACE}" >/dev/null 2>&1 || kubectl create namespace "${NAMESPACE}"

db_password="$(gcloud secrets versions access latest --secret "${DB_PASSWORD_SECRET}" --project "${PROJECT_ID}")"
dcr_key="$(gcloud secrets versions access latest --secret "${DCR_KEY_SECRET}" --project "${PROJECT_ID}")"
gma_client_id="$(gcloud secrets versions access latest --secret "${GMA_CLIENT_ID_SECRET}" --project "${PROJECT_ID}")"
gma_client_secret="$(gcloud secrets versions access latest --secret "${GMA_CLIENT_SECRET_SECRET}" --project "${PROJECT_ID}")"
encoded_password="$(python -c 'import sys; from urllib.parse import quote; print(quote(sys.argv[1], safe=""))' "${db_password}")"
database_url="postgresql+asyncpg://${DB_USER}:${encoded_password}@/${DB_NAME}?host=/cloudsql/${PROJECT_ID}:${REGION}:${DB_INSTANCE_NAME}"

secret_env_file="$(mktemp)"
trap 'rm -f "${secret_env_file}"' EXIT
chmod 600 "${secret_env_file}"
{
  printf 'DATABASE_URL=%s\n' "${database_url}"
  printf 'DCR_ENCRYPTION_KEY=%s\n' "${dcr_key}"
  printf 'GMA_CLIENT_ID=%s\n' "${gma_client_id}"
  printf 'GMA_CLIENT_SECRET=%s\n' "${gma_client_secret}"
} >"${secret_env_file}"

kubectl -n "${NAMESPACE}" create secret generic "${KUBERNETES_SECRET_NAME}" \
  --from-env-file "${secret_env_file}" \
  --dry-run=client \
  --output yaml | kubectl apply --namespace "${NAMESPACE}" --filename -

helm dependency build "${CHART_DIR}"
helm upgrade --install "${RELEASE_NAME}" "${CHART_DIR}" \
  --namespace "${NAMESPACE}" \
  --values "${CHART_DIR}/values-staging.yaml" \
  --set-string handler.googleCloudProject="${PROJECT_ID}" \
  --set-string handler.pubsubAudience="https://${HANDLER_HOST}/pubsub" \
  --set-string handler.dcrExpectedAudience="https://${HANDLER_HOST}" \
  --set-string handler.marketplaceProduct="${MARKETPLACE_PRODUCT}" \
  --set-string handler.ingress.host="${HANDLER_HOST}" \
  --set-string cloudSqlProxy.instanceConnectionName="${PROJECT_ID}:${REGION}:${DB_INSTANCE_NAME}" \
  --set-string handler.secret.existingName="${KUBERNETES_SECRET_NAME}" \
  --set-string handler.serviceAccount.name="${KSA_NAME}" \
  --set-string handler.serviceAccount.annotations."iam\.gke\.io/gcp-service-account"="${GSA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

printf '[install-staging] Deployment complete. Wait for readiness with: kubectl -n %s rollout status deploy/%s-handler\n' \
  "${NAMESPACE}" "${RELEASE_NAME}"
