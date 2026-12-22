@FEAT-000
Feature: FEAT-000 Foundation
  The Shared To-Do List preview provides a visible shell, a healthy backend,
  and isolated seeded access for foundation review.

  @FAC-001
  Scenario: Shared To-Do List shell opens and the backend reports healthy
    Given the Shared To-Do List preview is running
    When a reviewer opens the preview
    Then the Shared To-Do List shell is visible
    When the reviewer requests the backend health endpoint
    Then the backend responds that the service is healthy

  @FAC-002
  Scenario: Isolated preview bootstrap is repeatable
    Given an empty isolated preview database has been initialized
    When bootstrap provisions access and starter tasks for the preview
    Then the runtime-provisioned account can sign in through the backend
    And the starter tasks are available for the signed-in account
    When bootstrap is run again for the same preview database
    Then only one configured preview account exists
    And the same starter tasks remain without duplicates
