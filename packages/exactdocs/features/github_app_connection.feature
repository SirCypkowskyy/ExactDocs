Feature: An instance admin connects a GitHub App in the web UI
  As an instance admin who set ExactDocs up in the browser
  I want to connect a GitHub App there too
  So that private repositories need no file, environment variable, restart or pasted token

  Background:
    Given an instance without a GitHub App

  Scenario: An admin creates the app on GitHub
    When an instance admin starts to create a GitHub App and confirms it on GitHub
    And the browser comes back with GitHub's answer
    Then the app is connected without a restart
    And the app only reads contents, is not public and receives no events
    And an instance admin can add "acme/docs" with it

  Scenario: An admin connects an app that exists already
    When an instance admin enters the app's client ID and private key
    Then the app is connected without a restart
    And the key was tried on GitHub
    And neither the answer nor the database shows the key

  Scenario: Details GitHub does not accept are not saved
    When an instance admin enters another app's client ID with that private key
    Then the request fails with "github_app_refused"
    And no app is connected

  Scenario: A repository of another organization needs an app of its own
    Given an instance admin created a GitHub App
    And the library "/acme/docs" was added through the GitHub App
    When an instance admin asks whether the app is installed on "umbrella/handbook"
    Then the answer is that a new app is needed
    When an instance admin creates a GitHub App for "umbrella" and installs it on "umbrella/handbook"
    And an instance admin adds the repository "umbrella/handbook" with the GitHub App
    Then the library "/umbrella/handbook" is read
    When an instance admin removes the app of "umbrella"
    Then the library "/acme/docs" still syncs

  Scenario: An answer from GitHub that nobody asked for
    When the browser opens the return address with a code and a state this session did not start
    Then the request fails with "github_app_setup_failed"
    And no app is connected
    And GitHub was asked nothing about it

  Scenario: GitHub's answer works once
    Given an instance admin created a GitHub App
    When the browser comes back with GitHub's answer
    Then the request fails with "github_app_setup_failed"

  Scenario: The app was deleted on GitHub
    Given an instance admin created a GitHub App
    And the app was deleted on GitHub
    When an instance admin checks "acme/docs" with the credential kind "github_app"
    Then the request fails with "github_app_gone"
    When an instance admin starts to create a GitHub App and confirms it on GitHub
    And the browser comes back with GitHub's answer
    Then the app is connected without a restart
    And an instance admin can add "acme/docs" with it

  Scenario: Removing the app leaves the imported versions
    Given an instance admin created a GitHub App
    And the library "/acme/docs" was added through the GitHub App
    When an instance admin removes the app that reads 1 library
    And the library "/acme/docs" is synced
    Then the sync fails with "github_app_not_configured"
    And the versions of "/acme/docs" already imported are still served
