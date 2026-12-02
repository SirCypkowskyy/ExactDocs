@integration @postgres
Feature: A SQLite instance moves to PostgreSQL without a re-import
  As the operator of an instance that outgrew one process
  I want to move its SQLite database into PostgreSQL with one command
  So that its libraries, accounts, tokens and credentials come along and no client needs a new token

  Scenario: An operator moves a SQLite instance to PostgreSQL
    Given a SQLite instance with two libraries, a local admin, an API token and a repository credential
    And an empty PostgreSQL database
    When the operator moves the instance to that database with every process stopped
    And starts the server on PostgreSQL with the same secret key
    Then both libraries answer searches with the same chunks as before, without a re-import
    And the admin signs in with the same password
    And the API token still works
    And the private library syncs with its stored credential

  Scenario: A database that already holds an instance is refused
    Given a SQLite instance with two libraries, a local admin, an API token and a repository credential
    And a PostgreSQL database that already holds an ExactDocs instance
    When the operator moves the instance to that database with every process stopped
    Then the move is refused because the database is not empty
    And the PostgreSQL database is left as it was
