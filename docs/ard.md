# Architecture Requirements Document (ARD)

## Document Metadata

- **Product/Application:** Shared To-Do List
- **Version:** 1.0

---

## 1. Architecture Summary

Deploy one React application and one FastAPI service on a managed application platform, under the same HTTPS origin. FastAPI owns browser sessions, checks work-account access before every task operation, and stores the shared list in managed PostgreSQL. The existing work-account provider remains the authority on who belongs to the business and whose account is active.

The architecture supports one product feature: authorized team members can add title-only tasks, view the shared list, and mark open tasks complete. Completed tasks stay visible below open tasks. The provider is not yet confirmed; production sign-in depends on verifying that it can supply an authoritative active-membership check. The application must not substitute an email-domain match for that check.

## 2. Architecture Drivers

- PRD-FR-001 — Use existing active business work accounts; do not create separate app accounts.
- PRD-FR-002 — Accept a short, nonblank title and make the new open task visible to other team members when they load the list.
- PRD-FR-003 — Show one shared list with completed tasks distinguishable and below open tasks.
- PRD-FR-004 — Let any authorized team member complete any open task, regardless of who added it.
- PRD-NFR-001 — Deny unauthorized reads and writes at the API, including direct requests.
- CON-001 — The shared list is the only product feature; login is required for access.
- CON-002 — Use the existing work-account provider once confirmed.
- CON-003 — No fixed deadline, budget cap, or additional hosting, security, or compliance requirement is known.

## 3. Architecture Principles

1. Keep the deployment small: one same-origin application, one shared task store, and one work-account integration.
2. Enforce access server-side and fail closed when active membership cannot be verified within the approved freshness window.
3. Reuse established repository and platform patterns where appropriate.
4. Keep presentation, orchestration, domain, integration, and persistence concerns separated.

## 4. System Context

### 4.1 Actors

- Business owner and employees — Sign in with active work accounts and use the same list with identical task permissions.
- Designated business administrator — Owns hosting and work-account configuration, receives production alerts, and coordinates incident recovery. This operational role does not confer extra in-app task permissions.
- Work-account provider — Authenticates users and supplies authoritative business membership and account status.

### 4.2 External Systems

| ID | System | Purpose | Interface | Owner |
|---|---|---|---|---|
| EXT-001 | Existing work-account provider; vendor TBD (ARC-OQ-001) | Authenticate users and verify active business membership | Browser redirect and server-to-server identity and membership interfaces; provider-specific contracts TBD (ARC-OQ-001) | Designated business administrator for the integration; provider operates the service |
| EXT-002 | Managed application platform; vendor TBD (ARC-OQ-002) | Host the app and API; provide HTTPS, configuration, telemetry, and alerting | HTTPS and platform management interfaces | Designated business administrator for configuration; platform vendor operates the service |
| EXT-003 | Managed PostgreSQL service; vendor and plan TBD (ARC-OQ-002) | Store tasks and, in the proposed design, server-side sessions; provide database recovery | PostgreSQL over TLS; managed backup and restore interface | Designated business administrator for configuration and restore; database vendor operates the service |

## 5. Technology Stack

| Layer | Technology | Version/Constraint | Rationale |
|---|---|---|---|
| Frontend | React | Use the repository-supported React stack | Standard frontend technology stack for generated applications. |
| Backend | FastAPI | Use the repository-supported FastAPI stack | Standard backend API technology stack for generated applications. |
| Data | Managed PostgreSQL | Supported major version and recovery plan TBD (ARC-OQ-002) | A shared transactional store persists tasks and supports an atomic transition from open to complete. |
| Hosting | Managed application platform | Vendor and plan TBD (ARC-OQ-002); same HTTPS origin for React and FastAPI; separate hosted staging and production | Reduces server maintenance for a small business and allows work-account integration to be verified outside production. |

## 6. Logical Architecture

### 6.1 Components

#### COMP-001 — React User Interface

- **Responsibility:** Show sign-in, the title entry form, the shared list, and task completion controls. Show open tasks above completed tasks and distinguish both states without relying on color alone.
- **Inputs:** User actions and task API responses.
- **Outputs:** Same-origin API requests and user-visible task, empty, validation, and error states.
- **Dependencies:** COMP-002 and COMP-003.
- **Repository Area:** `TBD` (ARC-OQ-006).

#### COMP-002 — FastAPI Task Service

- **Responsibility:** Apply the access check, validate titles, and implement list, add, and complete operations.
- **Inputs:** Browser session, task title, or task ID, depending on the operation.
- **Outputs:** Task data or safe errors; audit events for access denials and committed task changes.
- **Dependencies:** COMP-003, COMP-004, and EXT-002 for operational logging.
- **Repository Area:** `TBD` (ARC-OQ-006).

#### COMP-003 — FastAPI Identity and Session Module

- **Responsibility:** Handle sign-in, bind sessions to verified work identities, and enforce the active-membership freshness rule.
- **Inputs:** Sign-in initiation and provider callback, browser session cookie, and provider membership results.
- **Outputs:** Browser session, access decision, or safe sign-in or access error.
- **Dependencies:** EXT-001 and COMP-004 under the proposed server-side session design.
- **Repository Area:** `TBD` (ARC-OQ-006).

#### COMP-004 — PostgreSQL Persistence

- **Responsibility:** Persist one shared task collection and apply transactional updates. The proposed design also stores server-side session records here, without requiring a separate cache service.
- **Inputs:** Authorized application queries and writes.
- **Outputs:** Task rows, committed change results, and server-side session state.
- **Dependencies:** EXT-003.
- **Repository Area:** `TBD` (ARC-OQ-006).

### 6.2 Data Flow

1. COMP-001 starts work-account sign-in through COMP-003. The browser is redirected to EXT-001, which authenticates the user and returns to the application's registered callback.
2. COMP-003 validates the provider response and verifies that the identity is an active account in the business before setting a secure session cookie. A rejected sign-in does not expose the list.
3. COMP-001 sends a same-origin list, add, or complete request. COMP-002 calls COMP-003 before reading or writing tasks. COMP-003 may use an affirmative membership result no more than five minutes old; otherwise it rechecks with EXT-001. A failed, indeterminate, or negative check blocks the operation.
4. COMP-002 validates authorized inputs and uses COMP-004 to read or update the list. Completion is an atomic transition. COMP-002 records access denials and committed task changes without titles.
5. COMP-001 renders the returned task state. A later load by another authorized user reads the same committed list; live synchronization is not required.

## 7. Architecture Decisions

### ARD-DEC-001 — Same-Origin Managed Deployment

- **Status:** Accepted
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

Host React and FastAPI on a managed application platform behind one HTTPS origin per environment. Use separate hosted staging and production deployments, databases, and work-account app registrations.

**Rationale**

Same-origin requests simplify browser session handling. Staging allows real work-account checks without exposing production tasks or using production credentials.

**Consequences**

- The platform must support routing the UI and API under one origin and isolating each environment's configuration.
- The business administrator maintains separate identity registrations and data stores.

**Alternatives Considered**

- Separate frontend and API origins with a browser-managed access token: not selected because the browser does not need to manage provider tokens or cross-origin API access.
- A business-operated server: not selected because the business chose managed hosting.

### ARD-DEC-002 — Managed PostgreSQL and One Shared Collection

- **Status:** Accepted
- **Related Requirements:** PRD-FR-002, PRD-FR-003, PRD-FR-004

**Decision**

Use managed PostgreSQL as the task system of record. Store one shared task collection with no user-specific or separate owner permissions. Keep completed tasks visible until the business sets a retention policy; do not add automatic removal in the first release. Start with an empty production list and let the team re-enter still-open tasks manually.

**Rationale**

The shared collection matches the single-list scope. Transactions support consistent completion when two people act on the same task, and manual re-entry avoids building an import workflow.

**Consequences**

- Tasks accumulate until a future retention policy is implemented, so list size and response times need monitoring.
- Existing notes and messages are not imported or copied automatically.

**Alternatives Considered**

- Managed MySQL: not selected; the business chose managed PostgreSQL.
- One-time import or automatic expiry: not selected for this release.

### ARD-DEC-003 — Work-Account Sessions and Membership Freshness

- **Status:** Accepted
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

FastAPI manages a secure browser session. Every task request requires a valid session and affirmative active-business membership. A previously successful membership check can be used for no more than five minutes. Recheck before allowing a request if the check is stale or missing, and deny access if the recheck fails or the account is inactive. Do not reuse a cached positive result once the application learns that the account is inactive.

**Rationale**

This bounds how long the app may rely on a prior check without requiring a provider call for every task request.

**Consequences**

- Once a check becomes stale, a provider outage can temporarily block task access.
- The five-minute window is measured from the last successful check. It does not establish how quickly the provider itself reflects a deactivation; confirm that behavior before production (ARC-OQ-001).

**Alternatives Considered**

- Provider lookup on every request: not selected because the business accepted a bounded reuse window.
- Session expiry alone or email-domain matching: not sufficient to establish current active membership.

### ARD-DEC-004 — Server-Side Session Storage

- **Status:** Proposed
- **Related Requirements:** PRD-FR-001, PRD-NFR-001

**Decision**

Use an opaque cookie backed by a PostgreSQL session record, including the last verified membership result and check time (assumption). Do not store provider tokens in the browser. Use anti-forgery controls on state-changing requests. Session lifetime and logout behavior are TBD (ARC-OQ-004).

**Rationale**

Server-side state allows FastAPI to invalidate sessions and enforce freshness consistently across service instances without adding another datastore.

**Consequences**

- A database outage prevents task access and may prevent session creation.
- Do not resume sessions from restored database state; require a fresh sign-in after a restore.

**Alternatives Considered**

- A self-contained session cookie: not proposed because session invalidation and membership freshness would still need coordination across instances.

### ARD-DEC-005 — Minimal Audit Trail

- **Status:** Accepted
- **Related Requirements:** PRD-NFR-001, PRD-FR-002, PRD-FR-004

**Decision**

Record access denials and committed task changes with timestamps and available account and task IDs, but no task titles. The designated business administrator owns production alerts and operational follow-up.

**Rationale**

These records help investigate access and task-state issues without copying task content into logs.

**Consequences**

- An account or task ID may be absent when a request is rejected before that identity or task is known.
- Audit storage, retention, and alert thresholds remain open (ARC-OQ-005).

**Alternatives Considered**

- Record only denials: not selected because it would omit task changes.
- Add a dedicated application sign-in history: not requested for the first release.

## 8. API and Integration Architecture

The operations below are proposed implementation contracts (assumption). No public API or separate API consumer is in scope. First-release route names are unversioned and shared by the same-origin UI and API.

### ARD-API-001 — Work-Account Sign-In and Membership Check

- **Type:** REST (proposed HTTP integration; exact provider protocol TBD in ARC-OQ-001)
- **Operation/Topic:** `GET /auth/login`, provider callback at `GET /auth/callback` if supported, and a server-to-server membership lookup whose endpoint is TBD (ARC-OQ-001).
- **Provider:** COMP-003 for app routes; EXT-001 for authentication and membership verification.
- **Consumers:** COMP-001 and the browser for sign-in; COMP-003 for provider verification.
- **Authentication:** Provider-supported federated sign-in and authenticated server-side verification. If the provider supports OpenID Connect, use authorization code flow with PKCE and verify issuer, audience, expiry, state, and nonce as applicable (assumption).
- **Versioning:** App routes are internal and unversioned; use the provider's supported integration version once confirmed (ARC-OQ-001).

**Request/Input Contract**

Sign-in initiation, a provider callback bound to that initiation, and membership verification using the validated provider account identity and configured business identifier. The actual provider fields and credentials are TBD (ARC-OQ-001).

**Response/Output Contract**

Successful sign-in sets a secure cookie and redirects to the list. Internal verification yields active, inactive, or indeterminate status; only active allows access.

**Error Handling**

Rejected or invalid sign-in returns to a safe sign-in error state without creating a session. If a membership check is required and the provider cannot verify active status, deny the task operation. Do not extend a stale positive result or expose provider diagnostics to the browser.

### ARD-API-002 — List Tasks

- **Type:** REST
- **Operation/Topic:** `GET /api/tasks`
- **Provider:** COMP-002.
- **Consumers:** COMP-001.
- **Authentication:** Valid session and affirmative active-business membership.
- **Versioning:** Internal, unversioned first-release route.

**Request/Input Contract**

No request body. The API resolves the single business list server-side.

**Response/Output Contract**

`200` with ordered tasks containing `id`, `title`, and `status` (`open` or `completed`). An empty list returns an empty collection. Every open task precedes every completed task; ordering within each group is TBD (ARC-OQ-003).

**Error Handling**

Return `401` without a valid session, `403` for denied membership, or `503` when required verification or the task store is unavailable. Return no task data on failure. A read may be retried after a transient failure.

### ARD-API-003 — Add a Task

- **Type:** REST
- **Operation/Topic:** `POST /api/tasks`
- **Provider:** COMP-002.
- **Consumers:** COMP-001.
- **Authentication:** Same membership check as ARD-API-002, plus anti-forgery validation.
- **Versioning:** Internal, unversioned first-release route.

**Request/Input Contract**

JSON with a `title` string only. Trim surrounding whitespace and reject a missing, empty, or whitespace-only title. The maximum length is TBD (ARC-OQ-003).

**Response/Output Contract**

`201` with the committed task's `id`, `title`, and `status` of `open`.

**Error Handling**

Use the access and availability errors above and `422` for invalid titles. A denial or validation failure creates no task. Creation is not idempotent; after an ambiguous network failure, reload the list before resubmitting rather than automatically retrying.

### ARD-API-004 — Complete a Task

- **Type:** REST
- **Operation/Topic:** `PUT /api/tasks/{task_id}/completion`
- **Provider:** COMP-002.
- **Consumers:** COMP-001.
- **Authentication:** Same membership check as ARD-API-002, plus anti-forgery validation.
- **Versioning:** Internal, unversioned first-release route.

**Request/Input Contract**

Task ID in the path; no request body. There is no task-creator permission check.

**Response/Output Contract**

`200` with the task in `completed` state. Completing an already completed task returns the same state without a second transition or duplicate task-change audit event.

**Error Handling**

Use the common access and availability errors; return `404` for an unknown task to an authorized caller. Authorize before looking up the task. The operation can be retried without repeating the state change.

## 9. Data Architecture

### DATA-001 — Task

- **Purpose:** Store the title and open or completed state of each task in the shared list.
- **System of Record:** Managed PostgreSQL (EXT-003).
- **Classification:** Internal. Titles are for routine internal work only; no customer data, sensitive employee data, or secrets.
- **Retention:** Completed tasks remain visible until the business sets a policy. No automatic removal or user-facing deletion in the first release (ARC-OQ-008).
- **Key Relationships:** Stable task ID; all tasks belong to the single shared collection. A task ID may be referenced in audit events. Task access is not tied to the account that created it.

### DATA-002 — Work Identity and Active Membership

- **Purpose:** Determine who is signed in and whether the account is active in the business.
- **System of Record:** EXT-001. An app session holds only the result needed to enforce local access, not a replacement account directory.
- **Classification:** Confidential (assumption).
- **Retention:** Provider-managed; tenant policy TBD (ARC-OQ-001). An app may rely on a successful membership result for at most five minutes.
- **Key Relationships:** The verified provider account and business identifiers bind the identity to a session and identify the actor in audit events when available.

### DATA-003 — Application Session

- **Purpose:** Bind an opaque browser cookie to server-side authentication and membership verification state (assumption).
- **System of Record:** Managed PostgreSQL (EXT-003), under the proposed session design.
- **Classification:** Restricted (assumption).
- **Retention:** Session lifetime and record cleanup TBD (ARC-OQ-004). Restored session records must not reauthorize users.
- **Key Relationships:** A session refers to one verified provider account and its latest membership decision.

### DATA-004 — Audit Event

- **Purpose:** Record a denial or committed task change with its timestamp and available account and task IDs.
- **System of Record:** Restricted managed log destination (assumption); selection TBD (ARC-OQ-005).
- **Classification:** Confidential (assumption).
- **Retention:** TBD (ARC-OQ-005).
- **Key Relationships:** Optional account and task identifiers. No task title, session cookie, or provider credential is stored in audit events.

### Data Migration

- **Required:** No.
- **Approach:** Start with an empty production list. Team members manually re-enter still-open tasks from notes and messages as needed. No import job or migration interface is needed.

## 10. Security Architecture

### ARD-SEC-001 — Authenticate and Authorize Every Task Operation

- **Related Requirements:** PRD-FR-001, PRD-NFR-001

The implementation must:

- Authenticate through the existing work-account provider and verify that the identity belongs to the business and is active. Apply the same server-side check to every task endpoint and enforce the five-minute maximum on cached positive results.
- Reject reads and writes when a session is missing or invalid, or when a required membership check is negative or cannot be completed. Apply checks before accessing task data.
- Use a `Secure`, `HttpOnly` cookie with a `SameSite` setting compatible with the confirmed sign-in flow, and independently validate state-changing requests against cross-site request forgery.

The implementation must not:

- Grant access based only on a browser-supplied identity, email suffix, previously issued identity token, UI route guard, or stale membership result.
- Place provider credentials or tokens in browser storage or grant owner-only task privileges.

### ARD-SEC-002 — Protect Stored Data, Configuration, and Audit Records

- **Related Requirements:** PRD-NFR-001

The implementation must:

- Use environment-scoped secret storage and least-privilege application credentials. Restrict access to databases, backups, and operational logs.
- Encrypt traffic and stored data, including managed database backups and audit storage, and use synthetic task content in hosted staging (assumption).
- Record denials and committed task changes without storing titles in logs. Render titles as text, not HTML. Communicate the task-title data policy to users; automated content classification is not assumed.

The implementation must not:

- Log task titles, request bodies containing titles, session cookies, tokens, secrets, or raw identity-provider assertions.
- Share production credentials, task data, or identity registrations with staging.

### Security Controls

- **Authentication:** Provider-backed work-account sign-in plus FastAPI-managed secure sessions; exact protocol and provider endpoints TBD (ARC-OQ-001).
- **Authorization:** Active business membership required on every task operation, using a positive result no more than five minutes old. Deny access on any failed required check.
- **Secrets Management:** Use the managed platform's environment-scoped secrets facility (assumption); do not store credentials in source code or frontend builds. The designated business administrator owns configuration.
- **Encryption:** HTTPS for browser and identity traffic, TLS for PostgreSQL connections, and managed encryption at rest for the database, backups, and audit storage (assumption). Confirm support when selecting services (ARC-OQ-002, ARC-OQ-005).
- **Audit Logging:** Record access denials and committed task creations and completions with timestamps and available account and task IDs, but no task titles. Restrict access to the log destination.
- **Dependency/CVE Scanning:** Enforced by BuildIQ's build checks
- **SBOM:** Not in scope for now

## 11. Reliability, Performance, and Scalability

### ARD-OPS-001 — Task API Response Time

- **Target:** In hosted staging, at least 95% of requests for each of listing, adding, and completing tasks finish within one second after sign-in, with 10 concurrent users and a starting dataset of 1,000 tasks including both open and completed tasks.
- **Validation Method:** Run a mixed workload with 10 authenticated concurrent users and record latency and success by operation. Measure end-to-end HTTP request time, including server-side membership work that occurs during the run, but not the interactive sign-in flow. Report error rates separately so fast failures do not count as successful task operations. The workload mix and measurement procedure are TBD (ARC-OQ-007). The dataset is a validation baseline, not a production task limit.

### ARD-OPS-002 — Database Recovery Point

- **Target:** No more than 24 hours of task changes lost after a database incident that requires restore.
- **Validation Method:** Configure managed backups or point-in-time recovery to meet the target. In a staging recovery drill, restore into an isolated database and compare the recovered task state and known write timestamps against the simulated incident time. Verify the recoverable point is no more than 24 hours before the incident.

### ARD-OPS-003 — Database Recovery Time

- **Target:** Restore a usable shared list within one business day of a database incident requiring restore.
- **Validation Method:** Time a staging drill from simulated incident onset until authorized users can sign in, list, add, and complete tasks against the restored database. Verify pre-restore sessions are not accepted and unauthorized requests remain blocked. Document the business-day convention in the runbook (ARC-OQ-007).

### ARD-OPS-004 — Membership Freshness

- **Target:** No task request may be authorized using a positive membership result more than five minutes old. Once the app recognizes an account as inactive, subsequent task operations for that account are denied.
- **Validation Method:** Use a controlled clock in integration tests to exercise requests just before and after the freshness boundary, and verify that failed rechecks never allow reads or writes. In hosted staging, deactivate a designated test account, verify denial after the required recheck, and document the provider's status propagation separately.

## 12. Observability

- **Logging:** Use structured operational and audit records with timestamps. Record denial reason categories and committed task mutations with available identifiers. Audit destination and retention are TBD (ARC-OQ-005).
- **Metrics:** Track task request volume, latency, and errors by operation; membership check outcomes and latency; database health; and backup and restore status (assumption). The weekly forgotten-task tally stays outside the app.
- **Tracing:** Correlate FastAPI, provider, and database activity via a request ID in structured logs (assumption). Do not include task bodies or credentials; no separate tracing service is assumed.
- **Alerting:** Route production alerts to the designated business administrator. Proposed signals include app or database unavailability, membership verification failures, task API error or latency degradation, and backup failures. Routing and thresholds are TBD (ARC-OQ-005).
- **Sensitive Data Restrictions:** Exclude titles, bodies containing titles, credentials, cookies, and tokens from logs, metrics, and traces. Avoid account and task IDs in metric labels; use them only in restricted logs where needed.

## 13. Deployment Architecture

- **Environments:** Local development and automated tests use isolated configuration and a simulated work-account provider where appropriate (assumption). Separate hosted staging has its own work-account registration, database, and secrets, and uses synthetic tasks. Production has its own registration, database, and secrets.
- **Deployment Model:** Deploy a React build and FastAPI service behind one HTTPS origin in each hosted environment. FastAPI alone accesses managed PostgreSQL over a restricted connection. Use hosted staging to verify real provider sign-in, membership, denial paths, and recovery before production use.
- **Configuration Management:** Separate nonsecret settings from secrets. Keep origins, callback addresses, and business identifiers environment-specific. The designated business administrator owns platform and provider configuration and documents backup and restore procedures. Provider, platform, and retention settings remain open where listed in Section 17.
- **Rollback:** Not in scope for now
- **Infrastructure as Code:** Not in scope for now

## 14. Testing Architecture

Required test levels:

- **Unit tests:** Validate title handling, ordering by open and completed state, repeat completion behavior, and membership freshness boundaries.
- **Integration tests:** Exercise PostgreSQL persistence, cross-user visibility, concurrent completion, session handling, and fail-closed behavior with controlled provider responses.
- **Contract tests:** Verify task API payloads and error responses. Once the provider is confirmed, verify how the integration interprets business membership and active-account status.
- **End-to-end tests:** In hosted staging, verify the owner and an employee reach the same initially empty list, add and view a task, and complete another user's task. Verify completed tasks remain visible below open tasks.
- **Security tests:** Verify that signed-out, outside-business, and inactive accounts cannot read or mutate tasks through direct API requests. Test provider failure after freshness expiry, request forgery protections, and absence of task content and credentials from telemetry.
- **Performance tests:** Run the staging workload for ARD-OPS-001. Validate recovery targets with the drills in ARD-OPS-002 and ARD-OPS-003.

Minimum quality expectations:

- **Coverage Threshold:** Enforced by BuildIQ's build checks
- **Blocking Security Severity:** Enforced by BuildIQ's build checks
- **Required Build/Lint Checks:** Enforced by BuildIQ's build checks

## 15. Architecture Constraints

- ARC-CON-001 — The implementation must follow the mandated technology stack in Section 5: React for the frontend and FastAPI for the backend.
- ARC-CON-002 — Run on a managed application platform with managed PostgreSQL. Each hosted environment uses one HTTPS origin for React and FastAPI. Staging and production must have separate databases and work-account app registrations.
- ARC-CON-003 — Use existing active business accounts only. The app may rely on a positive active-membership check for at most five minutes and must fail closed on an unsuccessful required recheck.
- ARC-CON-004 — Deliver one shared list only: title-only add, view, and complete. No private lists, separate owner task privileges, import feature, or automatic completed-task removal in the first release.
- ARC-CON-005 — Task titles may contain routine internal work only; no customer data, sensitive employee data, or secrets. Audit records must not include task titles.
- ARC-CON-006 — The designated business administrator owns hosting and work-account configurations and receives production alerts. No additional project-specific compliance obligation is known.

## 16. Risks and Trade-offs

| ID | Risk/Trade-off | Impact | Mitigation |
|---|---|---|---|
| ARC-RISK-001 | Provider, tenant identification, and active-status capabilities are unconfirmed. | Work-account login or deactivation enforcement may not be feasible as designed. | Confirm authoritative membership and account status, permissions, and propagation in staging before production. Do not substitute an email-domain check. |
| ARC-RISK-002 | Membership verification depends on the identity provider. | A provider outage can deny access when cached results expire; a recent deactivation may not be visible until recheck or provider propagation. | Enforce the five-minute freshness limit, deny after failed checks, and monitor provider verification outcomes. |
| ARC-RISK-003 | Completed tasks accumulate without automatic removal. | The list may become slower or harder to scan as volumes grow beyond the staging baseline. | Measure response time and list growth; revisit retention or list retrieval when evidence warrants it. |
| ARC-RISK-004 | Recovery depends on the managed database plan and administrator readiness. | A backup may be too old or restore may take longer than one business day. | Confirm recovery capabilities before selecting the plan and rehearse restoration in staging. |
| ARC-RISK-005 | Free-text titles can contain prohibited information. | Sensitive content could be visible to all active team members. | Communicate the title policy, restrict the list to authorized work accounts, and keep titles out of audit and operational telemetry. |

## 17. Open Architecture Questions

Owners below are proposed for the unresolved work. The designated business administrator's responsibility for production configuration and alerts is already agreed.

| ID | Question | Owner | Status | Decision/Due Date |
|---|---|---|---|---|
| ARC-OQ-001 | Which work-account provider and business tenant are in use? Confirm sign-in protocol, callback contract, authoritative membership and active-status interfaces, permissions, propagation behavior, and applicable provider retention. Do not enable production task access until authoritative verification is demonstrated. | Designated business administrator with application implementer | Open | Before identity configuration and hosted sign-in validation |
| ARC-OQ-002 | Which managed platform, PostgreSQL plan and supported major version, and deployment region will be used? Confirm same-origin routing, network isolation, secrets, encryption, backup scheduling, restore capabilities, and backup retention. | Designated business administrator with application implementer | Open | Before provisioning staging |
| ARC-OQ-003 | What maximum title length and ordering within the open and completed sections should the list use? | Business owner | Open | Before finalizing list behavior |
| ARC-OQ-004 | What are session expiry, logout, and cleanup rules? PostgreSQL-backed opaque sessions are the proposed starting point (assumption). | Application implementer with designated business administrator | Open | Before finalizing production session configuration |
| ARC-OQ-005 | Which managed audit destination, access permissions, and retention apply, and which alert thresholds and delivery channel should the administrator configure? A managed log destination is assumed. | Designated business administrator with application implementer | Open | Before production use |
| ARC-OQ-006 | Which repository paths and supported package versions implement each component, and who owns implementation? Paths stay TBD until the repository layout is confirmed. | Application implementer | Open | At implementation start |
| ARC-OQ-007 | What request mix and measurement procedure should the staging performance run use, and what operating calendar defines one business day for recovery? These details do not change the agreed targets. | Application implementer with designated business administrator | Open | Before running load and restore validation |
| ARC-OQ-008 | What longer-term task retention policy should replace retention without automatic removal? | Business owner | Open | Before introducing any automatic removal |

## 18. Feature Mapping

| Feature | Relevant Components | Decision IDs | Interface IDs | Security IDs |
|---|---|---|---|---|
| FEAT-001 — Shared To-Do List | COMP-001, COMP-002, COMP-003, COMP-004 | ARD-DEC-001, ARD-DEC-002, ARD-DEC-003, ARD-DEC-004, ARD-DEC-005 | ARD-API-001, ARD-API-002, ARD-API-003, ARD-API-004 | ARD-SEC-001, ARD-SEC-002 |