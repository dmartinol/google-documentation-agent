# Undo the GKE Documentation Agent Deployment

These commands remove the resources created by [README.md](README.md). Run
them from the repository root.

Load the local environment first:

```sh
set -a
source deploy/gke/.env
set +a
```

## Application-only removal

Use this when the GCP infrastructure should remain but the agent should be
removed:

```sh
helm uninstall documentation-agent --namespace documentation-agent || true
kubectl delete namespace documentation-agent --ignore-not-found=true || true
```

This removes the Helm release, Deployment, Service, ConfigMaps, namespace, and
the `documentation-agent-secrets` Secret.

## Full teardown

Use this only for the dedicated VPC and resources created by the runbook. It
deletes every firewall rule attached to `GCP_NETWORK`, so do not use this
procedure with a shared network.

```sh
gcloud container clusters delete "$CLUSTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

gcloud compute routers nats delete "$NAT_NAME" \
  --router="$NAT_ROUTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

gcloud compute routers delete "$NAT_ROUTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

for FIREWALL_RULE in $(gcloud compute firewall-rules list \
  --project="$GCP_PROJECT_ID" \
  --filter="network~${GCP_NETWORK}" \
  --format='value(name)'); do
  gcloud compute firewall-rules delete "$FIREWALL_RULE" \
    --project="$GCP_PROJECT_ID" \
    --quiet
done

gcloud compute networks subnets delete "$GCP_SUBNET" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

gcloud compute networks delete "$GCP_NETWORK" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

gcloud artifacts repositories delete documentation-agent \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --quiet || true

KUBE_CONTEXT="gke_${GCP_PROJECT_ID}_${GCP_REGION}_${CLUSTER_NAME}"
kubectl config delete-context "$KUBE_CONTEXT" || true
kubectl config delete-cluster "$KUBE_CONTEXT" || true
kubectl config delete-user "$KUBE_CONTEXT" || true
```

Artifact Registry deletion is optional. Skip that command if the copied images
should remain available for another environment.

## Remove an optional budget

If you created the optional budget, list the billing budgets and delete the
budget ID created for this deployment:

```sh
BILLING_ACCOUNT=$(gcloud billing projects describe "$GCP_PROJECT_ID" \
  --format='value(billingAccountName)' | sed 's|^billingAccounts/||')

gcloud billing budgets list \
  --billing-account="$BILLING_ACCOUNT"

gcloud billing budgets delete BUDGET_ID \
  --billing-account="$BILLING_ACCOUNT" \
  --quiet
```

## Local cleanup

These files contain local values or credentials and are git-ignored:

```sh
rm -f deploy/gke/.env deploy/gke/values-gke.yaml
```

## Notes

- Do not disable Google APIs during teardown. The project is shared and other
  applications may depend on those APIs.
- Cloud NAT can incur charges while idle, so delete it promptly after a
  temporary validation run.
- If a resource deletion reports a dependency, inspect the referenced resource
  in the Google Cloud console before retrying.
