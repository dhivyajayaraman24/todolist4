# Hosted Operations Runbook

This document prepares staging and production operations for the shared
to-do list. It records the required controls and evidence collection steps;
it does not assert that hosted provider, platform or recovery checks have
already run.

## Ownership

The designated business administrator owns staging and production
configuration, provider registrations, operational alert routing and
production alert response. Engineering owns application changes, schema
initialization commands and validation artifacts supplied to BuildIQ.

## Provisioning Gates

Staging and production must be separate managed deployments with separate
HTTPS origins, separate managed PostgreSQL databases, separate provider
registrations, separate provider credentials and environment-scoped secrets.
The frontend must call only same-origin `/api/...` routes. Provider URLs,
client credentials, bearer tokens and membership secrets stay in backend
environment variables.

Hosted deployments must set `APP_ENV=staging` or `APP_ENV=production` and
must not enable `PREVIEW_MODE`. `DATABASE_URL` is required in hosted
environments, must point to managed PostgreSQL and must require TLS. Database
network access must be restricted to the hosted backend runtime and approved
administrative maintenance paths. Credentials should use least privilege:
application runtime may read and write application tables, schema migration
credentials may change schema, and recovery operators may restore from backup
without receiving application provider secrets.

Storage, database backups and audit log sinks must be encrypted at rest.
Transport to the hosted origin, database and provider endpoints must use TLS.
Audit log access is restricted to the business administrator and approved
incident responders. Staging data must use synthetic task content only.
Production starts empty unless the business owner re-enters still-open work.
Do not seed hosted preview login accounts, use the preview bootstrap or expose
preview credentials in staging or production.

## Schema Initialization And Recovery Grants

Run schema initialization through the backend migration path before opening
traffic. The FastAPI startup path calls Alembic migrations using the configured
`DATABASE_URL`; hosted rollout should also run the same migration command from
the backend root during release preparation so failures are caught before
traffic is shifted.

Use separate operational grants:

- Runtime grant: connect over TLS and read/write application tables.
- Migration grant: run Alembic migrations and create/alter application schema.
- Recovery grant: restore staging or production backup material into an
  isolated target, compare recovered data and rotate traffic only after
  verification.
- Audit grant: read restricted audit events for investigations without access
  to provider secrets.

## Telemetry Contract

The backend emits structured JSON metric events through the
`simpletodo.telemetry` logger. Events include the request correlation ID but do
not include account IDs, task IDs, task titles, request bodies, provider tokens
or upstream error payloads.

Instrumented signals:

- `http.operation.count`, `http.operation.latency` and
  `http.operation.error`, labeled by safe operation name, status class and
  outcome. Operation names cover list, add, complete, auth, health and other.
- `provider.check.count` and `provider.check.latency`, labeled by provider
  registration name, check type and safe outcome.
- `health.database` and `health.database.latency`, recorded during
  `/api/health` database reachability checks.
- `health.backup`, recorded from hosted backup monitor status via
  `BACKUP_HEALTH_STATUS`.
- `task_list.size`, recorded as aggregate all/open/completed counts when the
  authorized task list is read.

Restricted audit rows may contain account IDs, provider identity IDs, task IDs
and the request correlation ID where needed for investigation. Those IDs must
not be promoted to metric labels or public logs.

## Alert Signals

Alert routing, retention and exact thresholds remain open hosted decisions for
the business administrator and implementer. Minimum signal coverage:

- Authentication provider check failures or latency degradation.
- Increased task list, add or complete error rate by operation.
- P95 task list, add or complete latency above the agreed hosted threshold.
- Database health check failure or elevated latency.
- Backup health status not reporting healthy within the agreed monitoring
  window.
- Unexpected task-list growth that indicates misuse or runaway automation.
- Audit log write failures or missing audit export.

BuildIQ remains responsible for dependency/CVE scanning, lint/build
validation and coverage enforcement. Do not duplicate those gates in hosted
operations evidence.

## ARD-OPS-001 Staging Workload Evidence

Evidence status: pending until hosted staging exists and the business
administrator agrees the workload mix and measurement procedure.

Agreed target to validate:

- 10 concurrent authenticated users.
- 1,000 initial mixed-state tasks.
- At least 95% of successful list, add and complete HTTP requests finish
  within 1 second for each operation.
- Measure end-to-end HTTP latency including membership authorization work.
- Exclude interactive login time from the operation latency window.
- Report list, add and complete success counts and error counts separately.
- Do not count fast failures as successful latency samples.
- The 1,000-task dataset is a staging measurement fixture, not a production
  capacity cap.

Evidence to attach after execution:

- Hosted staging origin and deployment version.
- Initial open/completed task counts.
- Concurrent-user setup and operation mix.
- Per-operation request counts, success counts, error counts, P50, P95 and
  maximum latency.
- Provider check outcome and latency summary for the same window.
- Database and backup health status for the same window.

## ARD-OPS-002 And ARD-OPS-003 Recovery Evidence

Evidence status: pending until hosted restore checks actually run.

Recovery procedure:

1. Declare a simulated incident onset time and freeze the evidence window.
2. Restore the latest eligible staging backup into an isolated staging restore
   target, never directly over active traffic.
3. Compare recovered task IDs, task status, creation timestamps and completion
   timestamps against the simulated incident state.
4. Confirm the recovered state satisfies RPO no more than 24 hours.
5. Invalidate all restored server sessions before allowing traffic.
6. Verify old cookies cannot access `/api/auth/session` or `/api/tasks`.
7. Verify unauthenticated requests remain denied.
8. Complete a fresh authorized sign-in, list, add and complete flow.
9. Record elapsed time from incident onset until that fresh flow succeeds.
10. Confirm RTO is within one business day using the agreed business calendar.

Evidence to attach after execution:

- Backup identifier, restore target and operator.
- Incident onset timestamp, backup timestamp and calculated data-loss window.
- Recovered task state comparison summary.
- Session invalidation timestamp.
- Old-cookie and unauthorized-request denial results.
- Fresh sign-in/list/add/complete result and elapsed recovery time.

Provider, hosting, backup retention, audit retention, alert routing and
business-day calendar choices remain undecided until the business
administrator and implementer record them for the hosted environments.
