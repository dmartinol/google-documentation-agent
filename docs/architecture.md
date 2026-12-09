# Google Documentation Agent Architecture

## Components

1. **Marketplace Handler** is a focused FastAPI service. It validates Google
   DCR software statements and Pub/Sub OIDC tokens, records procurement state,
   and calls the GMA OAuth tenant API.
2. **Cloud SQL PostgreSQL** stores entitlement/order state and encrypted DCR
   client registrations.
3. **GKE umbrella chart** deploys the handler beside the reusable Documentation
   Agent chart. The Documentation Agent is consumed only as a GHCR OCI Helm
   dependency.

## DCR flow

1. `POST /dcr` accepts an RFC 7591 request containing a Google
   `software_statement`.
2. The handler requires RS256, resolves the Google signing certificate, and
   verifies signature, issuer, audience, subject, and expiry.
3. The Commerce Procurement API must report the Google account and order as
   active and matching.
4. GMA creates an OAuth tenant for the order.
5. The client secret is Fernet-encrypted and stored with the order ID as the
   primary key.
6. Repeat requests for the same order return the original client ID and secret
   without creating another GMA tenant.

## Pub/Sub flow

1. A Google Pub/Sub push subscription sends an OIDC bearer token to
   `POST /pubsub`.
2. The handler verifies the token signature, issuer, and configured audience.
3. The Base64 Pub/Sub message is decoded and parsed as a procurement event.
4. Events are filtered by Marketplace product and persisted idempotently by
   entitlement ID.
5. The local state machine records approval, activation, plan-change, pending
   cancellation, cancellation, and deletion transitions.

## GKE deployment

- The handler uses a Kubernetes ServiceAccount annotated for Workload Identity.
- A Cloud SQL Auth Proxy sidecar provides the database connection path.
- Database and GMA credentials are injected from existing Kubernetes Secrets.
- Exposure is Ingress or Gateway API `HTTPRoute`, selected by chart values.
- The reusable Documentation Agent is deployed from the GHCR OCI chart and is
  not imported or copied into this repository.

The decision to use GKE rather than Agent Runtime is recorded in
[ADR 0001](adr/0001-gke-deployment.md).

## Boundaries

- This repository owns Google Marketplace integration and GCP deployment
  components only.
- The Marketplace Handler remains a separate FastAPI service.
- Excluded baseline runtime and deployment components are not part of this
  repository.
