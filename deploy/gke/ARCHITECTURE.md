# Documentation Agent GKE Deployment Architecture

## Scope

This architecture describes the agent-only GKE staging deployment. It deploys
the upstream Documentation Agent Helm chart and its LCORE sidecar.

It intentionally does not deploy:

- Marketplace Handler or GMA
- Cloud SQL PostgreSQL
- Pub/Sub
- Praxis
- Redis
- Browser demo UI
- OpenShift-specific components

## Deployment Diagram

```text
Operator workstation
  |
  | helm upgrade --install from GHCR
  v
GKE Autopilot control plane
  |
  | schedules private nodes
  v
GKE node
  |
  | Private Google Access
  v
Artifact Registry
  |
  | supplies pinned agent and LCORE images
  v
Documentation Agent Pod
  |-- Documentation Agent container
  |-- LCORE sidecar
  |
  |-- Kubernetes Secret
  |
  | ClusterIP Service
  v
kubectl port-forward / future internal consumer
  |
  | outbound requests
  v
Cloud Router / Cloud NAT
  |
  v
Red Hat SSO, model provider, EnMaas, and MCP endpoints
```

## Component Rationale

| Component | Why it is needed |
| --- | --- |
| Artifact Registry | Stores private, pinned copies of the Documentation Agent and LCORE images in GCP. Private GKE nodes can pull them without depending on Quay at runtime. |
| Dedicated VPC | Isolates this deployment from the project's shared `default` network. A custom-mode VPC also starts without the legacy default firewall rules. |
| Dedicated subnet and secondary ranges | Reserve explicit, non-overlapping address space for nodes, Pods, and Services. Predictable ranges simplify future peering and troubleshooting. |
| Private Google Access | Allows private GKE nodes to reach Artifact Registry and other Google APIs without assigning public IP addresses to nodes. |
| Cloud Router | Provides the regional attachment point for Cloud NAT. |
| Cloud NAT | Supplies outbound source NAT for public Red Hat SSO, model provider, EnMaas, and MCP endpoints. It is scoped to the dedicated subnet's primary and secondary ranges. |
| Private-node Autopilot cluster | Provides the managed Kubernetes runtime while keeping node VMs off the public internet. Autopilot manages node provisioning, repair, and upgrades. |
| Authorized control-plane network | Restricts the public Kubernetes API endpoint to the configured operator CIDR rather than allowing unrestricted public access. |
| Kubernetes namespace | Separates the agent workload from other workloads in the cluster. |
| Kubernetes Secret | Injects the LLM API key and A2A OAuth credentials without putting secrets in Helm values or Git. |
| Documentation Agent and LCORE Deployment | Runs the reusable agent and its LCORE integration as one managed workload with shared Pod networking. |
| ClusterIP Service | Exposes the agent only inside the cluster. `kubectl port-forward` provides a safe validation path without creating an external load balancer. |
| Disabled Ingress | Avoids an unnecessary external Application Load Balancer and public application endpoint. Praxis remains the intended future public edge. |

## Traffic Flows

1. The operator authenticates Helm to GHCR, pulls the chart, and submits the
   release to the GKE control plane.
2. GKE pulls the pinned agent and LCORE images from Artifact Registry through
   Private Google Access.
3. The Pod receives credentials from its Kubernetes Secret.
4. The Documentation Agent and LCORE send outbound requests through Cloud NAT.
5. The operator validates the service through `kubectl port-forward`.

No public inbound application route is created. The public control-plane
endpoint is restricted by authorized networks, but the agent Service remains a
private ClusterIP.

## Ingress Decision

An Ingress would not save a networking component. It is an inbound resource
and would add an external Application Load Balancer, forwarding rule, backend
service, health check, and external IP. It would not remove:

- Private Google Access, which is needed for Artifact Registry image pulls
- Cloud Router or Cloud NAT, which are needed for outbound access
- The dedicated VPC, subnet, or address ranges

Use `kubectl port-forward` for the first run. If Praxis later needs access
from outside this cluster, design an internal Gateway or private connectivity
path separately instead of exposing this agent through a public Ingress.

## Cost-Relevant Elements

- GKE Autopilot bills for Pod compute requests and usage.
- Cloud NAT incurs gateway, external-address, and data-processing charges while
  provisioned.
- Artifact Registry incurs storage charges and optional scanning charges.
- Logging, including NAT logging, can incur ingestion and retention charges.
- The dedicated VPC and subnet do not have an hourly charge.

Budgets alert but do not cap spend. For a temporary validation environment,
tear down the cluster and NAT when the test is complete. See
[UNDO.md](UNDO.md).
