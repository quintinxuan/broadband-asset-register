# Production Closure Design

## Purpose

Close the validated security, data-presentation, and migration-stability issues found in the full feature-branch review before merge.

## Scope

1. Keep login limiting keyed by trusted client IP and username, but bound its in-memory state, remove expired keys, and record at most one rate-limit audit event per blocked window. Normal success and failure audit behavior remains unchanged.
2. Give Caddy only `DOMAIN` and bind its nonstandard HTTPS port only to `NAS_LAN_IP`, whose initial documented value is `192.168.31.30`.
3. Render every current backup assignment instead of overwriting same-role records in the assignment page projection.
4. Freeze revision `0001` through `0003` as explicit historical Alembic DDL without runtime ORM imports, preserving their existing revision IDs and upgrade path.
5. Treat `%` and `_` in ledger search literally and select only the fields required for its safe rows; do not load encrypted credentials merely to determine mask state.

## Boundaries

No allocation business rule, existing database revision ID, public URL, password reveal behavior, or production database data is modified. Existing databases already at head do not rerun frozen revisions. Docker runtime validation remains NAS-only because Docker is unavailable locally.

## Verification

Each remedy receives a focused regression plus an ordinary control path. The full suite, whitespace check, NAS `docker compose config`, Caddy environment inspection, explicit host-port inspection, and HTTPS health check are required before deployment is claimed complete.
