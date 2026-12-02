Feature: The release check
  As an operator
  I want the web UI to tell me when a newer ExactDocs release exists
  So that the instance does not stay on an old release and miss its fixes

  Scenario: An operator sees that a newer release exists
    Given the update check is switched on
    And the server runs 0.11.0 and 0.12.0 is the latest release
    When an operator opens the web UI
    Then the operator is told that 0.12.0 is out, with its release notes
    And the request for it carried nothing but a generic user agent

  Scenario: Other accounts see nothing
    Given the update check is switched on
    And the server runs 0.11.0 and 0.12.0 is the latest release
    When an account that is not an operator opens the web UI
    Then it is refused the release check

  Scenario: The check is off until an operator switches it on
    Given a new instance with default settings
    And the server runs 0.11.0 and 0.12.0 is the latest release
    When the server runs
    Then it never asks for the latest release, and the operator is told of no release
    When an operator switches the check on in the web UI
    Then the operator is told that 0.12.0 is out, with its release notes

  Scenario: A check switched in the configuration cannot be switched in the web UI
    Given the update check is switched off in the configuration
    And the server runs 0.11.0 and 0.12.0 is the latest release
    When an operator switches the check on in the web UI
    Then the switch is refused, naming the configuration
    And it never asks for the latest release, and the operator is told of no release

  Scenario: The check goes through the instance's proxy
    Given the update check is switched on and an outbound HTTPS proxy is configured
    And the server runs 0.11.0 and 0.12.0 is the latest release
    When the check runs
    Then its request goes through that proxy
    And the operator is told that 0.12.0 is out, with its release notes

  Scenario: A failed check changes nothing
    Given the update check is switched on
    And the release source cannot be reached
    When the check runs
    Then the server keeps serving, logs it once at a low level, and the operator is told of no release
