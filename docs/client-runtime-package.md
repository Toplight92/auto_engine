# Client Runtime Package Generator

The generator creates a separate client runtime scaffold from the independent
runtime manifest: API, dedicated SQLite volume, client-scoped token, worker,
health check, and scheduler only for recurring workflows. Generated services
do not import Auto Engine or receive its credentials.

This is not deployment or a finished client product. Business task handlers
intentionally fail until implemented. Client authentication/authorization,
TLS, rate limits, monitoring, backups, and restore tests require review.
The API binds to localhost by default. SQLite is a single-instance starter
database, not a high-availability multi-instance solution.

Acceptance: deploy a sample package separately, stop Auto Engine, and verify
API health, job execution, scheduled enqueueing, persistence, restart recovery,
and backup restoration before calling the product production-ready.
