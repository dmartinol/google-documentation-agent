# ADR 0001: Use GKE for the Google Documentation Agent

## Status

Accepted

## Context

The Google Documentation Agent consists of a Marketplace Handler control plane and a reusable Documentation Agent runtime. The handler must continue to serve Google Marketplace DCR and Pub/Sub traffic, validate Google-signed JWTs and OIDC tokens, persist state in Cloud SQL PostgreSQL, and remain deployable through the existing Helm chart.

Google offers several managed deployment targets. The two most relevant alternatives are:

- **Agent Runtime** on Google Cloud
- **Google Kubernetes Engine (GKE)**

## Decision

Use GKE Autopilot as the deployment target for this repository.

## Considered Alternatives

### Agent Runtime

Agent Runtime is a fully managed, opinionated runtime for deploying, operating, and scaling agentic applications. It supports custom containers, Secret Manager-backed environment variables, custom service accounts, Private Service Connect interfaces, CMEK, autoscaling, metrics, and OpenTelemetry.

However, it is not a drop-in replacement for the Marketplace Handler:

- It expects the container to listen on `0.0.0.0:8080`.
- It uses a single-container runtime contract, which removes the current Cloud SQL Auth Proxy sidecar model.
- Its underlying API requires Google OAuth and wraps non-2xx responses in its own error envelope.
- It does not preserve the existing Helm dependency model used to deploy the
  reusable Documentation Agent from its OCI chart.

Agent Runtime is therefore better suited to a future Google-native agent workload than to this Marketplace control plane.

### GKE

GKE preserves the current architecture:

- `POST /dcr` and `POST /pubsub` remain directly exposed with custom-domain audiences.
- Google-signed JWTs and Pub/Sub OIDC tokens can be validated directly.
- Cloud SQL connectivity continues through the Auth Proxy sidecar.
- The reusable Documentation Agent continues to be consumed as a Helm
  dependency from GHCR.
- Workloads remain portable at the container and Helm layer to OpenShift, on-premises, or another cloud runtime.

GKE also provides the best balance between Google-managed operation and compatibility with the existing Kubernetes-based deployment model.

## Consequences

- Keep GKE Workload Identity, the Cloud SQL Auth Proxy sidecar, and the existing Helm chart structure.
- Do not add Agent Runtime deployment support to this repository.
- Keep the base Helm chart portable and place GKE-specific settings in `values-gke.yaml`.
- Do not add OpenShift-specific deployment components to this repository; future OpenShift or AWS deployments should consume the Documentation Agent chart directly.
