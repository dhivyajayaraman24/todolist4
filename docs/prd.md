# Product Requirements Document (PRD)

## Document Metadata

- **Product/Application:** Shared To-Do List
- **Version:** 1.0

---

## 1. Executive Summary

Give the owner and employees of a small business one shared to-do list behind their existing work login. The list is the only product feature: team members can add a task by title, view tasks, and mark them complete. The goal is to reduce the number of tasks the team forgets each week.

## 2. Problem Statement

Tasks are scattered across notes and messages. The owner and employees repeatedly discover tasks they forgot to do because they lack one shared place to see what still needs attention.

## 3. Product Vision

The team has one place to capture work as it comes up and see what still needs doing, without searching through notes and messages.

## 4. Goals and Success Measures

### 4.1 Goals

- Give the owner and employees one shared place to capture and track tasks.
- Reduce the average number of tasks forgotten per week after launch.

### 4.2 Success Measures

| ID | Measure | Baseline | Target | Measurement Method |
|---|---|---:|---:|---|
| KPI-001 | Average forgotten tasks per week | TBD (OQ-002) | Lower than the pre-launch weekly average | Tally forgotten tasks each week before and after launch, then compare the weekly averages. Count a task only if it was missed because no one remembered it when action was needed. |

## 5. Scope

### 5.1 In Scope

- Existing work-account login for all active work accounts in the business.
- One shared list where authorized team members add title-only tasks, view tasks, and mark tasks complete.
- Completed tasks remain visible below open tasks.

### 5.2 Out of Scope

- Personal or multiple lists, public access, personal-account signup, and separate task permissions for the owner.
- Task editing, deletion, reopening, assignments, notes, due dates, and reminders.
- In-app reporting for forgotten-task counts.

## 6. Personas and Users

### PERSONA-001 — Business Owner

- **Description:** Small-business owner and participant in the shared list.
- **Primary Need:** See what work remains without checking separate notes and messages.
- **Key Pain Point:** The team repeatedly discovers tasks it forgot to do.

### PERSONA-002 — Employee

- **Description:** Team member who uses an active business work account.
- **Primary Need:** Capture tasks and see what remains open or has been completed.
- **Key Pain Point:** Tasks can be missed when they are recorded in different places.

## 7. Assumptions and Dependencies

### Assumptions

- ASM-001 — The team maintains the weekly forgotten-task tally outside the app (assumption).

### Dependencies

- DEP-001 — Confirm the existing work-account provider and how it identifies active accounts in the business before configuring login and access (OQ-001).

## 8. Functional Requirements

### PRD-FR-001 — Sign In With a Work Account

- **Priority:** Must
- **Feature:** FEAT-001
- **Persona:** PERSONA-001, PERSONA-002

**Requirement**

The system shall let the owner and employees sign in with their existing active business work accounts without creating separate app accounts.

**Business Rationale**

The team can use accounts it already has to reach the shared list.

**Acceptance Criteria**

1. The owner and an employee each sign in with an active business work account and reach the same shared list.
2. If the work-account provider rejects sign-in, the user does not reach the list and sees that sign-in did not succeed.

---

### PRD-FR-002 — Add a Task

- **Priority:** Must
- **Feature:** FEAT-001
- **Persona:** PERSONA-001, PERSONA-002

**Requirement**

The system shall let any authorized team member add an open task using only a short title.

**Acceptance Criteria**

1. After a team member submits a title, the new task appears as open and is visible to another authorized team member when they load the list.
2. Submitting a blank or whitespace-only title creates no task and indicates that a title is required.

---

### PRD-FR-003 — View the Shared List

- **Priority:** Must
- **Feature:** FEAT-001
- **Persona:** PERSONA-001, PERSONA-002

**Requirement**

The system shall show authorized team members the same list, with completed tasks visibly distinguished and displayed below open tasks.

**Acceptance Criteria**

1. When the list contains both open and completed tasks, every open task appears before every completed task, and users can tell the two states apart.
2. When the list contains no tasks, the user sees that it is empty and can add the first task.

---

### PRD-FR-004 — Mark a Task Complete

- **Priority:** Must
- **Feature:** FEAT-001
- **Persona:** PERSONA-001, PERSONA-002

**Requirement**

The system shall let any authorized team member mark any open task complete, regardless of who added it.

**Acceptance Criteria**

1. When an employee completes a task added by someone else, it leaves the open section and remains visible below open tasks.
2. When another authorized team member loads the list after that change, they see the task as completed.

## 9. Non-Functional Requirements

### PRD-NFR-001 — Restrict Access to Active Business Accounts

- **Category:** Security
- **Priority:** Must

**Requirement**

The system shall restrict all task reads and updates to authenticated users with active work accounts in the business.

**Acceptance Criteria**

1. Signed-out users and users signed in with an account outside the business cannot load task data, add a task, or mark a task complete, including through direct requests.
2. Once a work account is recognized as inactive, attempts using that account to read or change tasks are denied and leave the list unchanged.

## 10. User Journeys

### JOURNEY-001 — Capture and Complete a Team Task

1. An employee signs in with an active work account and opens the shared list.
2. The employee enters a short task title; the task appears as open.
3. Another team member opens the list, sees the task, and marks it complete after doing the work.
4. The task remains visible below open tasks when the team views the list.

**Related Requirements:** PRD-FR-001, PRD-FR-002, PRD-FR-003, PRD-FR-004, PRD-NFR-001

## 11. Feature Breakdown

### FEAT-001 — Shared To-Do List

- **Summary:** One work-account-protected list where the owner and employees add, view, and complete title-only tasks.
- **Priority:** Must
- **Related Requirements:** PRD-FR-001, PRD-FR-002, PRD-FR-003, PRD-FR-004, PRD-NFR-001

## 12. Constraints

- CON-001 — The first release has one product feature: the shared to-do list. Login is required for access.
- CON-002 — Use existing business work accounts; the provider is not yet confirmed.
- CON-003 — No fixed deadline, budget cap, or additional hosting, security, or compliance constraint is known.

## 13. Risks

| ID | Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|---|
| RISK-001 | The work-account provider or its membership checks are not confirmed. | Login and access validation may be delayed. | Not assessed | Confirm the provider and how it identifies active business accounts before testing access. |
| RISK-002 | The team continues leaving tasks only in notes and messages. | The list may not reduce forgotten tasks. | Not assessed | Set the expectation at rollout that the shared list is where the team captures tasks. |
| RISK-003 | The team applies different counting rules before and after launch. | The weekly averages may not be comparable. | Not assessed | Use the agreed definition of a forgotten task in both periods. |

## 14. Open Questions

| ID | Question | Owner | Status | Decision/Due Date |
|---|---|---|---|---|
| OQ-001 | Which work-account provider is in use, and how does it identify active accounts in the business? | Unassigned | Open | Before login setup |
| OQ-002 | Who will keep the weekly tally, what are the pre- and post-launch measurement windows, and what baseline does the tally establish? | Unassigned | Open | Set the measurement plan before baseline collection; record the baseline before launch |
| OQ-003 | Is there a title-length limit, and how should tasks be ordered within the open and completed sections? | Unassigned | Open | Before list behavior is finalized |
| OQ-004 | When will the first release launch, and will it start with a pilot or the whole team? | Unassigned | Open | Before rollout |
| OQ-005 | Will the team bring existing open tasks into the list, and what onboarding or support does it need? | Unassigned | Open | Before rollout |

## 15. Release and Rollout Considerations

- **Target Release:** First release; launch timing is open (OQ-004).
- **Rollout Approach:** Pilot or whole-team launch is open (OQ-004). Confirm work-account access and collect the baseline before launch.
- **Migration Considerations:** Decide whether to bring over existing open tasks from notes and messages (OQ-005).
- **Training/Support Considerations:** Decide what onboarding or support the team needs for work-account login and the shared list (OQ-005).

## 16. Definition of Product Success

The product is successful when:

- The post-launch weekly average of forgotten tasks is lower than the pre-launch weekly average, using the same counting rule.
- All Must-priority requirements are accepted.
- Required quality, security, and compliance outcomes are evidenced, including verification that unauthorized users cannot view or change tasks.