Feature: FEAT-001 Shared To-Do List
  The Shared To-Do List lets authorized team members sign in with work accounts,
  create routine work, and see the same open and completed tasks.

  @FEAT-001 @FAC-001
  Scenario: Owner and employee sign in and see the same shared tasks
    Given the isolated identity provider simulation accepts an owner account
    And the shared list contains open and completed routine work
    When the owner signs in with a work account
    Then the owner sees the shared list with the same open and completed tasks
    When an employee signs in with a work account from another browser session
    Then the employee sees the same shared list as the owner

  @FEAT-001 @FAC-002
  Scenario: Rejected sign-in explains the failure and allows another attempt
    Given the isolated identity provider simulation rejects a work account sign-in
    When a team member tries to sign in with that work account
    Then the sign-in screen explains that sign-in did not succeed
    And the team member can try signing in again with a work account

  @FEAT-001 @FAC-003
  Scenario: A new open task appears for another authorized team member
    Given an authorized owner is signed in to an empty shared list
    When the owner adds "Prepare the closing register count"
    Then the task appears as open in the shared list
    When an authorized employee loads the shared list later
    Then the employee sees "Prepare the closing register count" as an open task

  @FEAT-001 @FAC-004
  Scenario: Empty and whitespace task titles are rejected without changing the list
    Given an authorized employee is signed in to an empty shared list
    When the employee submits an empty task title
    Then the form shows "Enter a task title."
    And the shared list remains empty
    When the employee submits a task title containing only spaces
    Then the form shows "Enter a task title."
    And the shared list remains empty

  @FEAT-001 @FAC-005
  Scenario: Open and completed sections show counts with completed work distinct
    Given an authorized owner is signed in to a shared list with open and completed routine work
    When the owner views the shared list
    Then the Open tasks section shows the number of open tasks
    And the Completed tasks section shows the number of completed tasks
    And every completed task is visually distinct from open tasks
    And every completed task appears below all open tasks

  @FEAT-001 @FAC-006
  Scenario: Empty list directs the team to add the first task
    Given an authorized employee is signed in to an empty shared list
    When the employee views the shared list
    Then "No tasks yet" directs the employee to the task form
    When the employee adds "Print the weekly appointment sheet"
    Then the shared list shows "Print the weekly appointment sheet" as the first open task

  @FEAT-001 @FAC-007
  Scenario: Employee completes another account's task and another account sees it later
    Given an authorized owner has already added "Call the afternoon courier" as an open task
    And an authorized employee is signed in to the same shared list
    When the employee marks "Call the afternoon courier" complete
    Then the task moves to the Completed tasks section
    When another authorized account loads the shared list later
    Then "Call the afternoon courier" appears completed in the shared list
