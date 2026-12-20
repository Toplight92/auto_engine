# Independent Client Runtime Boundary

Auto Engine is the engineering factory. A completed client product must run in
its own deployment after handover; it must not depend on the Auto Engine process
remaining online.

The client runtime contract records the intended boundary for each project:
- a client-specific application/runtime namespace;
- a separate database or strictly isolated schema and client-scoped credentials;
- background workers, plus a client-owned scheduler when the workflow is scheduled;
- client-managed backups, health checks, logs, alerting, and restore procedures;
- source/build artifacts and operational documentation for handover.

The generated manifest is **planning metadata only**. It does not generate a
complete deployable application, create hosting resources, provision databases,
configure provider secrets, or prove independent operation. Its deployment
status therefore remains `not_deployed` until a real deployment adapter and
post-deployment verification exist.

A future acceptance test must deploy a sample client product to a runtime
separate from Auto Engine, stop Auto Engine, and verify that the client
application, database, background work, and scheduled jobs continue operating.
