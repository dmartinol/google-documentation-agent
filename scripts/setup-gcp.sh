#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID}"
REGION="${REGION:-us-central1}"
CLUSTER_NAME="${CLUSTER_NAME:-google-documentation-agent}"
NAMESPACE="${NAMESPACE:-google-documentation-agent}"
GSA_NAME="${GSA_NAME:-google-documentation-agent-handler}"
KSA_NAME="${KSA_NAME:-google-documentation-agent-handler}"
DB_INSTANCE_NAME="${DB_INSTANCE_NAME:-google-documentation-agent}"
DB_NAME="${DB_NAME:-marketplace_handler}"
DB_USER="${DB_USER:-marketplace_handler}"
DB_TIER="${DB_TIER:-db-g1-small}"
PUBSUB_TOPIC="${PUBSUB_TOPIC:-google-marketplace-procurement}"
PUBSUB_SUBSCRIPTION="${PUBSUB_SUBSCRIPTION:-google-marketplace-procurement-push}"
PUBSUB_PUSH_SA="${PUBSUB_PUSH_SA:-google-documentation-agent-pubsub}"
HANDLER_URL="${HANDLER_URL:-}"
CREATE_CLUSTER="${CREATE_CLUSTER:-false}"
CLOUD_SQL_NETWORK="${CLOUD_SQL_NETWORK:-}"
DB_PASSWORD_SECRET="${DB_PASSWORD_SECRET:-google-documentation-agent-db-password}"
DCR_KEY_SECRET="${DCR_KEY_SECRET:-google-documentation-agent-dcr-key}"
GMA_CLIENT_ID_SECRET="${GMA_CLIENT_ID_SECRET:-google-documentation-agent-gma-client-id}"
GMA_CLIENT_SECRET_SECRET="${GMA_CLIENT_SECRET_SECRET:-google-documentation-agent-gma-client-secret}"
AGENT_LLM_API_KEY_SECRET="${AGENT_LLM_API_KEY_SECRET:-google-documentation-agent-agent-llm-api-key}"
A2A_AUTH_CLIENT_ID_SECRET="${A2A_AUTH_CLIENT_ID_SECRET:-google-documentation-agent-a2a-auth-client-id}"
A2A_AUTH_CLIENT_SECRET_SECRET="${A2A_AUTH_CLIENT_SECRET_SECRET:-google-documentation-agent-a2a-auth-client-secret}"
LCORE_MODEL_API_KEY_SECRET="${LCORE_MODEL_API_KEY_SECRET:-google-documentation-agent-lcore-model-api-key}"
LCORE_MODEL_BASE_URL_SECRET="${LCORE_MODEL_BASE_URL_SECRET:-google-documentation-agent-lcore-model-base-url}"

GSA_EMAIL="${GSA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
PUBSUB_SA_EMAIL="${PUBSUB_PUSH_SA}@${PROJECT_ID}.iam.gserviceaccount.com"

log() {
  printf '[setup-gcp] %s\n' "$1"
}

gcloud config set project "${PROJECT_ID}"
gcloud services enable \
  cloudbuild.googleapis.com \
  cloudcommerceprocurement.googleapis.com \
  cloudsql.googleapis.com \
  container.googleapis.com \
  iam.googleapis.com \
  pubsub.googleapis.com \
  secretmanager.googleapis.com \
  servicemanagement.googleapis.com

if [[ "${CREATE_CLUSTER}" == "true" ]] && ! gcloud container clusters describe "${CLUSTER_NAME}" \
  --region "${REGION}" >/dev/null 2>&1; then
  log "Creating regional GKE cluster ${CLUSTER_NAME}"
  gcloud container clusters create-auto "${CLUSTER_NAME}" \
    --region "${REGION}" \
    --enable-private-nodes
fi

log "Ensuring handler Google service account"
gcloud iam service-accounts create "${GSA_NAME}" \
  --display-name "Google Documentation Agent Marketplace Handler" 2>/dev/null || true

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member "serviceAccount:${GSA_EMAIL}" \
  --role "roles/cloudsql.client" \
  >/dev/null
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member "serviceAccount:${GSA_EMAIL}" \
  --role "roles/cloudcommerceprocurement.admin" \
  >/dev/null
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member "serviceAccount:${GSA_EMAIL}" \
  --role "roles/secretmanager.secretAccessor" \
  >/dev/null

log "Configuring Workload Identity"
gcloud iam service-accounts add-iam-policy-binding "${GSA_EMAIL}" \
  --role "roles/iam.workloadIdentityUser" \
  --member "serviceAccount:${PROJECT_ID}.svc.id.goog[${NAMESPACE}/${KSA_NAME}]" \
  >/dev/null

log "Ensuring Cloud SQL PostgreSQL instance"
if ! gcloud sql instances describe "${DB_INSTANCE_NAME}" >/dev/null 2>&1; then
  if [[ -n "${CLOUD_SQL_NETWORK}" ]]; then
    gcloud sql instances create "${DB_INSTANCE_NAME}" \
      --database-version POSTGRES_16 \
      --tier "${DB_TIER}" \
      --region "${REGION}" \
      --availability-type ZONAL \
      --storage-auto-increase \
      --network "${CLOUD_SQL_NETWORK}" \
      --no-assign-ip
  else
    gcloud sql instances create "${DB_INSTANCE_NAME}" \
      --database-version POSTGRES_16 \
      --tier "${DB_TIER}" \
      --region "${REGION}" \
      --availability-type ZONAL \
      --storage-auto-increase
  fi
fi

if ! gcloud sql databases describe "${DB_INSTANCE_NAME}" --database "${DB_NAME}" >/dev/null 2>&1; then
  gcloud sql databases create "${DB_NAME}" --instance "${DB_INSTANCE_NAME}"
fi

password_file="$(mktemp)"
trap 'rm -f "${password_file}"' EXIT
chmod 600 "${password_file}"
if gcloud secrets describe "${DB_PASSWORD_SECRET}" >/dev/null 2>&1; then
  gcloud secrets versions access latest --secret "${DB_PASSWORD_SECRET}" >"${password_file}"
else
  openssl rand -hex 32 >"${password_file}"
  gcloud secrets create "${DB_PASSWORD_SECRET}" --data-file "${password_file}"
fi
gcloud sql users set-password "${DB_USER}" \
  --instance "${DB_INSTANCE_NAME}" \
  --password "$(cat "${password_file}")"

for secret_name in \
  "${DCR_KEY_SECRET}" \
  "${GMA_CLIENT_ID_SECRET}" \
  "${GMA_CLIENT_SECRET_SECRET}" \
  "${AGENT_LLM_API_KEY_SECRET}" \
  "${A2A_AUTH_CLIENT_ID_SECRET}" \
  "${A2A_AUTH_CLIENT_SECRET_SECRET}" \
  "${LCORE_MODEL_API_KEY_SECRET}" \
  "${LCORE_MODEL_BASE_URL_SECRET}"; do
  gcloud secrets describe "${secret_name}" >/dev/null
done

log "Ensuring Pub/Sub topic"
gcloud pubsub topics create "${PUBSUB_TOPIC}" 2>/dev/null || true

log "Ensuring Pub/Sub push service account"
gcloud iam service-accounts create "${PUBSUB_PUSH_SA}" \
  --display-name "Google Documentation Agent Pub/Sub push" 2>/dev/null || true
gcloud iam service-accounts add-iam-policy-binding "${PUBSUB_SA_EMAIL}" \
  --role "roles/iam.serviceAccountTokenCreator" \
  --member "serviceAccount:${PUBSUB_SA_EMAIL}" >/dev/null

if [[ -n "${HANDLER_URL}" ]]; then
  log "Creating or updating push subscription"
  if gcloud pubsub subscriptions describe "${PUBSUB_SUBSCRIPTION}" >/dev/null 2>&1; then
    gcloud pubsub subscriptions modify-push-config "${PUBSUB_SUBSCRIPTION}" \
      --push-endpoint "${HANDLER_URL}/pubsub" \
      --push-auth-service-account "${PUBSUB_SA_EMAIL}" \
      --push-auth-token-audience "${HANDLER_URL}/pubsub"
  else
    gcloud pubsub subscriptions create "${PUBSUB_SUBSCRIPTION}" \
      --topic "${PUBSUB_TOPIC}" \
      --push-endpoint "${HANDLER_URL}/pubsub" \
      --push-auth-service-account "${PUBSUB_SA_EMAIL}" \
      --push-auth-token-audience "${HANDLER_URL}/pubsub"
  fi
else
  log "HANDLER_URL is empty; create the push subscription after DNS is available"
fi

log "GCP setup complete"
