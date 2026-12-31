Feature: Private GitHub repositories are read through a GitHub App
  As an operator whose organization keeps its documentation on GitHub
  I want ExactDocs to read chosen repositories as a GitHub App
  So that no library depends on one person's access token

  Background:
    Given the instance is configured with a GitHub App installed on "acme/docs"

  Scenario: A private repository is imported through the GitHub App
    When an instance admin adds "acme/docs" with the credential kind "github_app"
    Then the library "/acme/docs" is imported
    And no access token is stored for the library "/acme/docs"

  Scenario: A sync long after the import needs no new credential
    Given the library "/acme/docs" was added through the GitHub App more than one hour ago
    When its branch version is synced
    Then the sync succeeds with a newly issued token

  Scenario: The app is not installed on the repository
    When an instance admin checks "acme/secret" with the credential kind "github_app"
    Then the request fails with "github_app_no_access"
    And the message says to install the app on that repository

  Scenario: The app does not widen what a person can read
    Given the GitHub App is also installed on "acme/secret"
    And "bob" may create libraries but is not an instance admin
    When "bob" adds "acme/secret" with the credential kind "github_app"
    Then the request is refused as forbidden
    And GitHub was asked nothing about it

  Scenario: Access is revoked on GitHub
    Given the library "/acme/docs" was added through the GitHub App
    When the app is uninstalled from "acme/docs" and the library is synced
    Then the sync fails with "github_app_no_access"
    And the versions of "/acme/docs" already imported are still served

  Scenario: Someone suspends the app on GitHub
    Given the library "/acme/docs" was added through the GitHub App
    When the app is suspended on GitHub and the library is synced
    Then the sync fails with "github_app_suspended"
    And the message says to unsuspend the app, not to install it
    And the versions of "/acme/docs" already imported are still served

  Scenario: An admin is told that the app can be chosen
    When an instance admin asks whether the instance has a GitHub App
    Then the answer names the GitHub the app reads repositories on
    And the answer holds no secret

  Scenario: The way to install the app is known
    When an instance admin asks where the GitHub App is installed
    Then the answer is the app's installation page on GitHub

  Scenario: An admin sees which repositories an app reads
    When an instance admin asks where the GitHub App is installed
    Then "acme/docs" is listed as a repository of "acme", and "acme/secret" is not

  Scenario: An admin sees where the app is installed before a repository is checked
    When an instance admin asks whether the app is installed on "acme/docs"
    Then the answer is that it is installed
    When the app is uninstalled from "acme/docs" on GitHub
    And an instance admin asks whether the app is installed on "acme/docs"
    Then the answer is that it is not installed

  Scenario: A library says what it is read with
    Given the library "/acme/docs" was added with an access token
    When an instance admin switches "/acme/docs" to the GitHub App
    Then the library "/acme/docs" is read with the "github_app"
    And its access token is no longer stored

  Scenario: An app of the server's configuration is read-only
    When an instance admin enters the app's client ID and private key
    Then the request is refused because the configuration sets the app
