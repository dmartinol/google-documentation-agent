# Google Documentation Agent Architecture

The Google Documentation Agent repository contains two deployment concerns:

1. A Marketplace Handler service that implements Google Cloud Marketplace
   Dynamic Client Registration and receives Google OIDC-protected Pub/Sub
   procurement events.
2. A GKE Helm umbrella chart that deploys the handler alongside the reusable
   Documentation Agent chart.

The Documentation Agent runtime remains platform-neutral and is consumed only
through its Helm chart. Google-specific configuration, service accounts,
Pub/Sub, Cloud SQL, and Marketplace integration stay in this repository.

## Staging target

- Runtime: GKE.
- Handler state: Cloud SQL PostgreSQL.
- Identity: GKE Workload Identity.
- Pub/Sub: Google OIDC-authenticated push subscription.
- Caller: Gemini staging.

## Boundaries

- No Documentation Agent Python imports.
- No Google code in the Documentation Agent repository.
- No browser UI in the initial scaffold.
- No Redis or distributed rate limiting in the initial scaffold.
- No OpenShift or Cloud Run deployment components in the final chart.

