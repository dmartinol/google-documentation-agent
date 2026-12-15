# Deploy the Documentation Agent to GKE

This runbook deploys only the upstream Documentation Agent chart and its LCORE
sidecar. It does not deploy the Marketplace Handler, Cloud SQL, Pub/Sub, GMA,
or Praxis.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the deployed architecture and the
reason each component is required. See [UNDO.md](UNDO.md) when you need to
remove the application or tear down every resource created by this runbook.

Run all commands from the repository root.

This is intentionally a user-owned first run. Run the commands personally and
monitor the resulting resources in the Google Cloud console. The commands below
are not wrapped in an automated test or deployment script.

## Prerequisites

Copy the environment template and populate the non-secret values:

```sh
cp deploy/gke/.env.example deploy/gke/.env
```

Then load the environment:

```sh
set -a
source deploy/gke/.env
set +a
```

`deploy/gke/.env` is git-ignored and may contain credentials. Do not commit it.

Set `GCP_CONTROL_PLANE_AUTHORIZED_CIDR` to the public IPv4 address or approved
CIDR that will access the Kubernetes API. For a single workstation, use a
`/32` value. If your public IP changes, update this value before running
`gcloud container clusters get-credentials`.

To replace the template placeholder with your current workstation address for
this shell session, run:

```sh
if [[ "$GCP_CONTROL_PLANE_AUTHORIZED_CIDR" == "replace-with-your-public-IPv4/32" ]]; then
  export GCP_CONTROL_PLANE_AUTHORIZED_CIDR="$(curl -4fsS https://checkip.amazonaws.com | tr -d '\r\n')/32"
fi

echo "Control-plane authorized CIDR: $GCP_CONTROL_PLANE_AUTHORIZED_CIDR"
```

The command must show a real CIDR such as `203.0.113.10/32`. A value beginning
with `replace-with` causes cluster creation to fail.

Refresh Google Cloud authentication if needed:

```sh
gcloud auth login
```

## Prepare Artifact Registry

```sh
gcloud services enable artifactregistry.googleapis.com compute.googleapis.com
gcloud services enable container.googleapis.com

if ! gcloud artifacts repositories describe documentation-agent \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create documentation-agent \
    --repository-format=docker \
    --location="$GCP_REGION" \
    --project="$GCP_PROJECT_ID" \
    --labels=app=documentation-agent,environment=staging
fi

gcloud artifacts repositories update documentation-agent \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --update-labels=app=documentation-agent,environment=staging
```

## Populate Artifact Registry

Log Podman in to Artifact Registry. `gcloud auth configure-docker` configures
Docker, not Podman:

```sh
gcloud auth print-access-token |
  podman login "${GCP_REGION}-docker.pkg.dev" \
    --username oauth2accesstoken \
    --password-stdin
```

If a Quay source repository requires authentication, also run:

```sh
podman login quay.io
```

Copy the Documentation Agent image:

```sh
export RHDA_IMAGE_TAG="amd64-3592b54"
export RHDA_SOURCE_IMAGE="quay.io/dmartino/documentation-agent:${RHDA_IMAGE_TAG}"
export RHDA_DEST_IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/documentation-agent/documentation-agent:${RHDA_IMAGE_TAG}"

podman pull --platform linux/amd64 "$RHDA_SOURCE_IMAGE"
podman tag "$RHDA_SOURCE_IMAGE" "$RHDA_DEST_IMAGE"
podman push "$RHDA_DEST_IMAGE"
```

Copy the LCORE image with the evidence-metadata updates:

```sh
export LCORE_IMAGE_TAG="0091aa27"
export LCORE_SOURCE_IMAGE="quay.io/dmartinol/lightspeed-stack:${LCORE_IMAGE_TAG}"
export LCORE_DEST_IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/documentation-agent/lightspeed-stack:${LCORE_IMAGE_TAG}"

podman pull --platform linux/amd64 "$LCORE_SOURCE_IMAGE"
podman tag "$LCORE_SOURCE_IMAGE" "$LCORE_DEST_IMAGE"
podman push "$LCORE_DEST_IMAGE"
```

For traceability, record the source image digests in the deployment ticket.
Tags can be moved; digests cannot.

## Create the dedicated network and GKE Autopilot cluster

The agent uses a dedicated VPC so subnet changes, Cloud NAT, and GKE-created
firewall rules cannot affect applications in the project's shared `default`
network.

Before creating the resources, confirm that the primary, Pod, Service, and
control-plane CIDRs do not overlap VPC peering, VPN, Interconnect, or on-prem
ranges.

```sh
if ! gcloud compute networks describe "$GCP_NETWORK" \
  --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud compute networks create "$GCP_NETWORK" \
    --subnet-mode=custom \
    --project="$GCP_PROJECT_ID"
fi

if ! gcloud compute networks subnets describe "$GCP_SUBNET" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud compute networks subnets create "$GCP_SUBNET" \
    --network="$GCP_NETWORK" \
    --region="$GCP_REGION" \
    --range="$GCP_SUBNET_CIDR" \
    --secondary-range="${GCP_PODS_RANGE_NAME}=${GCP_PODS_CIDR},${GCP_SERVICES_RANGE_NAME}=${GCP_SERVICES_CIDR}" \
    --enable-private-ip-google-access \
    --project="$GCP_PROJECT_ID"
else
  echo "Using existing subnet: $GCP_SUBNET"
  gcloud compute networks subnets update "$GCP_SUBNET" \
    --region="$GCP_REGION" \
    --project="$GCP_PROJECT_ID" \
    --enable-private-ip-google-access
fi

if ! gcloud compute routers describe "$NAT_ROUTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud compute routers create "$NAT_ROUTER_NAME" \
    --network="$GCP_NETWORK" \
    --region="$GCP_REGION" \
    --project="$GCP_PROJECT_ID"
fi

if ! gcloud compute routers nats describe "$NAT_NAME" \
  --router="$NAT_ROUTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud compute routers nats create "$NAT_NAME" \
    --router="$NAT_ROUTER_NAME" \
    --region="$GCP_REGION" \
    --project="$GCP_PROJECT_ID" \
    --nat-custom-subnet-ip-ranges="${GCP_SUBNET}:ALL" \
    --auto-allocate-nat-external-ips \
    --enable-logging
fi

gcloud container clusters create-auto "$CLUSTER_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --network="$GCP_NETWORK" \
  --subnetwork="$GCP_SUBNET" \
  --cluster-secondary-range-name="$GCP_PODS_RANGE_NAME" \
  --services-secondary-range-name="$GCP_SERVICES_RANGE_NAME" \
  --enable-private-nodes \
  --master-ipv4-cidr="$GCP_MASTER_IPV4_CIDR" \
  --enable-master-authorized-networks \
  --master-authorized-networks="$GCP_CONTROL_PLANE_AUTHORIZED_CIDR"

gcloud container clusters get-credentials "$CLUSTER_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION"

gcloud container clusters update "$CLUSTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --update-labels=app=documentation-agent,environment=staging
```

If the cluster should also have a private control-plane endpoint, add
`--enable-private-endpoint` and access it through an approved network path.

The `Service` remains a private `ClusterIP`. No Ingress is created because an
Ingress is inbound-only and would add an external Application Load Balancer,
forwarding rule, backend service, health check, and external IP. It would not
remove Private Google Access, Cloud NAT, the router, or the dedicated VPC.

## Permit GKE image pulls

Image pulls use the GKE node service account, not Workload Identity.
This is a GKE-specific identity layer. In the Google Lightspeed Cloud Run
deployment, the service's runtime service account accesses Google APIs, while
Cloud Run handles image deployment through its managed deployment path. In
GKE, the node service account must be able to pull the private Artifact
Registry images directly.
A Kubernetes `Role` cannot replace this Google IAM binding. Kubernetes RBAC
authorizes access to Kubernetes API resources; it cannot authorize kubelet
access to Artifact Registry.

```sh
NODE_SA=$(gcloud container clusters describe "$CLUSTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --format='value(nodePools[0].config.serviceAccount)')

if [[ -z "$NODE_SA" || "$NODE_SA" == "default" ]]; then
  PROJECT_NUMBER=$(gcloud projects describe "$GCP_PROJECT_ID" \
    --format='value(projectNumber)')
  NODE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
fi

gcloud artifacts repositories add-iam-policy-binding documentation-agent \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --member="serviceAccount:${NODE_SA}" \
  --role="roles/artifactregistry.reader"
```

This grants read access only to the `documentation-agent` Artifact Registry
repository.

If image pulls already succeed, the effective node service account has enough
registry access and no additional grant is required. Validate why pulls work
with read-only commands before requesting any broader permission:

```sh
PROJECT_NUMBER=$(gcloud projects describe "$GCP_PROJECT_ID" \
  --format='value(projectNumber)')
NODE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
echo "Node service account: $NODE_SA"

POD=$(kubectl -n documentation-agent get pod \
  -l app.kubernetes.io/instance=documentation-agent \
  -o jsonpath='{.items[0].metadata.name}')

kubectl -n documentation-agent get pod "$POD" \
  -o jsonpath='{range .status.containerStatuses[*]}{.name}{"\t"}{.image}{"\t"}{.state}{"\n"}{end}'

gcloud artifacts repositories get-iam-policy documentation-agent \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --flatten='bindings[].members' \
  --filter="bindings.members:serviceAccount:${NODE_SA}" \
  --format='table(bindings.role,bindings.members)'

gcloud projects get-iam-policy "$GCP_PROJECT_ID" \
  --flatten='bindings[].members' \
  --filter="bindings.members:serviceAccount:${NODE_SA}" \
  --format='table(bindings.role,bindings.members)'
```

A `roles/artifactregistry.reader` result at either the repository or project
level explains the successful pull. If neither command returns a reader role,
inspect the full repository policy for `allUsers` or `allAuthenticatedUsers`;
those members make the repository public and are not equivalent to granting
the node service account least-privilege access.

In a project where the default Compute Engine service account has
`roles/editor`, image pulls already work because Editor includes Artifact
Registry read permissions. This is sufficient for the deployment but is not
least privilege. Do not remove the project-level Editor role without first
identifying every workload that uses the default service account. The safer
end-state is a dedicated node service account with repository-scoped
`roles/artifactregistry.reader`, but that change requires GCP IAM approval and
impact analysis across the shared project.

`PERMISSION_DENIED: Permission
'artifactregistry.repositories.setIamPolicy' denied` means that the active
Google account is authenticated but is not allowed to change IAM policy on
that repository. Re-authenticating does not fix this. Ask the project owner,
or another user with Artifact Registry admin permission on the repository, to
run the same `NODE_SA` lookup and binding. Alternatively, ask them to grant
the active account a role that includes
`artifactregistry.repositories.setIamPolicy`, then rerun the command. Do not
make the Artifact Registry repository public as a workaround.

## Deploy the agent

Create the namespace and Secret first:

```sh
kubectl create namespace documentation-agent

kubectl -n documentation-agent create secret generic documentation-agent-secrets \
  --from-literal=AGENT_LLM_API_KEY="$AGENT_LLM_API_KEY" \
  --from-literal=A2A_AUTH_CLIENT_ID="$A2A_AUTH_CLIENT_ID" \
  --from-literal=A2A_AUTH_CLIENT_SECRET="$A2A_AUTH_CLIENT_SECRET" \
  --dry-run=client -o yaml | kubectl apply -f -
```

Create a local values file from the committed example:

```sh
cp deploy/gke/values-gke.yaml.example deploy/gke/values-gke.yaml
```

Edit `deploy/gke/values-gke.yaml` and replace all placeholders. The file is
git-ignored.

Authenticate Helm to the private Documentation Agent chart on GHCR. GHCR hosts
the Helm chart as an OCI artifact; Artifact Registry hosts the runtime images
that Kubernetes pulls after rendering the chart:

```sh
printf '%s\n' "$GHCR_CHART_TOKEN" |
  helm registry login ghcr.io \
    --username dmartinol \
    --password-stdin
```

Install the agent-only chart:

```sh
helm upgrade --install documentation-agent \
  oci://ghcr.io/dmartinol/charts/documentation-agent \
  --version "$CHART_VERSION" \
  --namespace documentation-agent \
  --values deploy/gke/values-gke.yaml \
  --timeout 20m
```

Use an immutable chart version, such as
`0.1.0-ci.<run-number>.<run-attempt>`, for repeatable deployments. The
`0.1.0-snapshot` tag is mutable and is suitable only for temporary testing.
The install intentionally does not use `--wait` or `--atomic` for the first
Autopilot deployment. Helm records the release immediately, while the
deployment can remain pending until Autopilot provisions its first nodes.

### Handle Autopilot cold start

An Autopilot cluster can have zero nodes until its first workload triggers
node provisioning. A transient Pod event such as `0/0 nodes are available`
can therefore be normal immediately after the first Helm install. The GCP
console warning that system pods cannot be scheduled on a zero-node cluster is
also expected.

With the install command above, Helm should not wait for rollout. If a
previous install used `--atomic` and timed out, it rolled the release back
rather than leaving an unready deployment installed. Check whether the release
and deployment exist before retrying that older flow:

```sh
helm list -n documentation-agent
kubectl -n documentation-agent get deployment,pod -o wide
```

Check progress with read-only commands:

```sh
gcloud container clusters describe "$CLUSTER_NAME" \
  --region="$GCP_REGION" \
  --project="$GCP_PROJECT_ID" \
  --format='value(status,conditions)'

kubectl get nodes -o wide

kubectl -n documentation-agent get deployment,pod -o wide

kubectl -n documentation-agent get events \
  --sort-by=.lastTimestamp
```

If the Pod remains unschedulable for more than several minutes, inspect the
full deployment and event details. Common causes include cluster provisioning
not reaching `RUNNING`, exhausted subnet or secondary-range capacity, quota
limits, or resource requests that Autopilot cannot satisfy.

## Validate

```sh
kubectl -n documentation-agent rollout status deployment/documentation-agent
kubectl -n documentation-agent port-forward svc/documentation-agent 8081:80
curl -fsS http://127.0.0.1:8081/a2a/health
```

### Troubleshoot LCORE startup

The Documentation Agent can report health before it performs an inference
call. LCORE, however, renders `agent.llm.baseUrl` and `agent.llm.model` into
its inference-provider configuration at startup. If `values-gke.yaml` still
contains `https://model.example.invalid/v1` or `replace-with-model`, the agent
container may become ready while LCORE fails to start or fails its TCP probe.

Replace both placeholders with a model endpoint and model name supported by
the API key stored in `AGENT_LLM_API_KEY`. Then inspect the sidecar before and
after applying the updated values:

```sh
POD=$(kubectl -n documentation-agent get pod \
  -l app.kubernetes.io/instance=documentation-agent \
  -o jsonpath='{.items[0].metadata.name}')

kubectl -n documentation-agent get pod "$POD" -o wide
kubectl -n documentation-agent logs "$POD" -c lcore
kubectl -n documentation-agent logs "$POD" -c lcore --previous
```

If the LCORE image is pulled successfully, the node service account already
has enough Artifact Registry access. Do not grant it broader permissions
solely to fix an application startup failure.

The example values keep the Service private and disable Ingress. Set
`agent.publicUrl` to the externally reachable URL, normally the Praxis
gateway route, even when the chart does not create that route itself.

## Monitor cost

Google Cloud billing data can lag, and a budget sends alerts; it does not cap
spend or shut down resources.

Create an optional monthly project budget:

```sh
BILLING_ACCOUNT=$(gcloud billing projects describe "$GCP_PROJECT_ID" \
  --format='value(billingAccountName)' | sed 's|^billingAccounts/||')

gcloud billing budgets create \
  --billing-account="$BILLING_ACCOUNT" \
  --display-name="documentation-agent-gke" \
  --budget-amount="$BUDGET_AMOUNT" \
  --calendar-period=month \
  --filter-projects="projects/${GCP_PROJECT_ID}" \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.9 \
  --threshold-rule=percent=1.0 \
  --threshold-rule=percent=0.8,basis=forecasted-spend
```

Monitor costs in the console:

- **Billing → Reports** for project and service spend.
- **Billing → Cost table** for SKU-level detail.
- **Billing → Budgets & alerts** for threshold notifications.
- **Kubernetes Engine** for cluster and workload resource usage.

Main billable components are GKE Autopilot Pod compute, Cloud NAT gateway and
external addresses, NAT data processing, Artifact Registry storage, logging,
and optional vulnerability scanning. A dedicated VPC and subnet do not have a
separate hourly charge, but Cloud NAT can continue to incur charges while it
exists.

A project-filtered budget includes every application in the project. For exact
deployment-only attribution, use a dedicated GCP project or configure BigQuery
billing export and analyze service, SKU, label, and resource-level data.
Artifact Registry and GKE support labels, but labels are not uniformly
supported on VPC, subnet, router, and NAT resources, so label filtering alone
is incomplete.

For a temporary validation run, follow [UNDO.md](UNDO.md) promptly after
testing to stop the main ongoing charges.
