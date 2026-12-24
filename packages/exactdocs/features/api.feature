Feature: Versioned REST API
  As a developer of the web UI or the CLI
  I want one documented API with stable conventions
  So that every client behaves the same against any instance

  Background:
    Given ExactDocs is running with the demo catalog

  Scenario: The API describes itself
    When I fetch the OpenAPI description
    Then every operation has a stable operation ID and documented error responses

  Scenario: Errors have one shape
    When I request the library "/vuejs/docs"
    Then the response status is 404
    And the error code is "not_found"
    And the error has a message

  Scenario: Every answer has a request ID the server made
    When I send the request ID "mine" and request the library "/vuejs/docs"
    Then the answer has a request ID other than "mine"
    And the error repeats the request ID

  Scenario: An unexpected error is found in the log by its request ID
    Given the instance is served on a loopback port
    And I am signed in to the served instance
    And reading a library fails unexpectedly
    When I request the library "/acme/payments"
    Then the response status is 500
    And the error repeats the request ID
    And the log entry with the traceback has the request ID
