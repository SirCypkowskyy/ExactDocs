Feature: Admins set how large a repository ExactDocs fetches
  Big monorepos are where version-accurate docs help most. The limits that refuse a repository
  as too large are settings with room for such repositories, and a refusal names the setting
  that raises the limit it hit.

  Background:
    Given the fixture docs repository is built and served

  Scenario: A repository with a large tree previews with the default limits
    Given a repository whose tree listing is 20 MB and holds 140000 files
    And ExactDocs runs with its default limits
    When an admin previews it to add it as a library
    Then the preview lists its files

  Scenario: An admin raises a fetch limit
    Given EXACTDOCS_MAX_FETCH_FILES is set to 300
    And a selection that checks out 250 files
    When the version is imported
    Then the import does not fail with "repository_too_large"

  Scenario: A fetch over the file limit names the setting to raise
    Given EXACTDOCS_MAX_FETCH_FILES is set to 200
    And a selection that checks out 250 files
    When the version is imported
    Then the import fails with "repository_too_large" naming EXACTDOCS_MAX_FETCH_FILES

  Scenario: A fetch over the byte limit names the setting to raise
    Given EXACTDOCS_MAX_FETCH_BYTES is set to 400000
    And a selection that checks out 3 articles of 200000 bytes each
    When the version is imported
    Then the import fails with "repository_too_large" naming EXACTDOCS_MAX_FETCH_BYTES

  Scenario: An image outside the selection over the byte limit is skipped naming the setting
    Given EXACTDOCS_MAX_FETCH_BYTES is set to 400000
    And a selection whose article references an image of 300000 bytes outside it
    When the version is imported
    Then the import does not fail with "repository_too_large"
    And the job lists the image "img/big.png" as skipped with a reason naming EXACTDOCS_MAX_FETCH_BYTES

  Scenario: The error names the setting to raise
    Given EXACTDOCS_MAX_TREE_LISTING_BYTES is set to 1048576
    And a repository whose tree listing is 2 MB and holds 14000 files
    When an admin previews it to add it as a library
    Then it fails with "repository_too_large"
    And the message names EXACTDOCS_MAX_TREE_LISTING_BYTES
