# Ahanroba deployment

Use `compose.production.yaml` as the complete application Compose file. It expects externally managed infrastructure. The development Compose project contains local services and development credentials and must stay separate.

Set each required variable in the deployment secret manager. The `:?required` expressions fail before startup if a required value is empty. Run `docker compose -f compose.production.yaml config --quiet` to check interpolation without printing resolved secrets. Provision the external network `resana-production` and restrict it to trusted services. Configure TLS and route only the web-facing origins listed below. The API must be reachable on the private network by its service name `ahanroba-api:8000`. Wait for `/readyz` before enabling traffic.

## Shared network

Attach the database, broker, cache, Core and the authenticated search proxy to the existing `resana-production` Docker network. Every service explicitly joins `products` so migration jobs can resolve these hosts before the API starts. Coolify reads the network name before Compose expands environment variables. Keep the literal name in the production file. Restrict the OpenSearch node to its private internal network. Set `AHANROBA_SEARCH_OPENSEARCH_URL` to `http://resana-search:9200` for the private proxy and pass `AHANROBA_SEARCH_OPENSEARCH_USERNAME=ahanroba` and `AHANROBA_SEARCH_OPENSEARCH_PASSWORD` separately. Set `AHANROBA_SEARCH_QDRANT_API_KEY` for Qdrant. Keep both endpoints private and use TLS when available.

For an isolated environment, put the network override in a second Compose file such as `compose.site.yaml` and use `docker compose -f compose.production.yaml -f compose.site.yaml config --quiet`. Use the same files for deployment. In Coolify, supply the merged manifest with the target network name already resolved.

```yaml
networks:
  products:
    external: true
    name: resana-staging
```

## Database and identity

Use separate PostgreSQL credentials for migrations and the runtime application role. The runtime role must have neither superuser privileges nor BYPASSRLS. Follow the database grants shipped with this product. Back up the database before the migration job. Set `RESANA_KAFKA_BOOTSTRAP` to the broker used by the participating services and grant the worker access to the topics in the product's event contracts.

Standalone mode works with only the primary Core edition. Leave `CORE_INTERNAL_URL` and `KADR_API_URL` unset to disable partner calls. For integrated mode, register `deploy/resana/product.yaml` with the shared Core installation. `CORE_PUBLIC_URL` is the public HTTPS issuer and `CORE_INTERNAL_URL` is the corresponding private origin. Set `AHANROBA_WEB_URL` to the public HTTPS origin of `ahanroba-web:3000` in both projects. Use origins without trailing slashes. Keep `CORE_CLIENT_SECRET_AHANROBA_API` identical on both sides.

## Federation and storage

This release uses Ahanroba's primary Core for normal login and platform calls. Supply `AHANROBA_CORE_PUBLIC_URL`, `AHANROBA_CORE_INTERNAL_URL` and that edition's API, search, import and agent secrets. The primary issuer provides `/oauth/jwks`. Configure its AI layer with a free model allowlist. Do not put provider credentials in the Next app. Keep the primary API secret distinct from the shared Core partner secret.

The shared Core v2 issuer supplies tokens for Kadr and the companion. It provides `/.well-known/jwks.json`. Leave legacy manifest registration disabled. For partner access, configure the Kadr organisation mapping and verified identity in both systems. Restrict `KADR_API_URL` to the trusted target API.

Set a base64-encoded 32-byte contact encryption key and the shared contact hash key. Provision private OpenSearch and Qdrant indexes, separate Redis settings for the API and search, and the S3 bucket with CORS restricted to the web origin. The S3 public endpoint must support browser access to presigned requests. Assign the agent's runtime role access to its tables after migration. Configure production jobs using the scheduler documented in the repository.

Before rollout, verify an import, search, a user-approved outreach action and a scoped Kadr transfer with a test organisation. Check that a user outside that organisation cannot transfer a profile.
