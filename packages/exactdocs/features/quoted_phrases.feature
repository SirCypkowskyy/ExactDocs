Feature: A quoted phrase matches only those words, next to each other and in that order
  As an AI coding agent, or a person who knows the exact wording of an error message
  I want a phrase in double quotes to match only the text that has those words in that order
  So that "too large" finds the sentence I remember, not every chunk that says "too" or "large"

  Unquoted words stay alternatives: any of them matches, as before (`identifier_tokens`). A
  phrase is matched against the headings and the text a reader sees, without letter case, as
  the index cuts words; never against the identifier parts the index adds.

  Background:
    Given a version with one chunk saying "the file is too large to import"
    And another chunk saying "large files are skipped, which is too bad"

  Scenario: a quoted phrase matches only the words in that order
    When I search it in bm25 mode for "\"too large\""
    Then the first chunk is returned
    And the second is not

  Scenario: an unquoted query is unchanged
    When I search it in bm25 mode for "too large"
    Then both chunks are returned

  Scenario: a quoted phrase and free words together
    Given another chunk saying "a value too large for its column is cut"
    When I search it in bm25 mode for "import \"too large\""
    Then every result contains "too large"
    And the results are ranked as the words "import", "too" and "large" rank them

  Scenario: a quoted single identifier behaves as the identifier
    Given another chunk saying "the server answers repository_too_large when a clone is too large"
    When I search it in bm25 mode for "\"repository_too_large\""
    Then the results are the same as for "repository_too_large"

  Scenario: letter case and spacing inside the quotes do not matter
    When I search it in bm25 mode for "\"Too    LARGE\""
    Then the first chunk is returned
    And the second is not

  Scenario: curly quotes are quotes too
    When I search it in bm25 mode for "“too large”"
    Then the first chunk is returned
    And the second is not

  Scenario: a phrase at the end of a sentence matches
    Given another chunk saying "Uploads stop when the archive is too large."
    When I search it in bm25 mode for "\"archive is too large\""
    Then the third chunk is returned
    And the first is not

  Scenario: a quote that is never closed is a plain character
    When I search it in bm25 mode for "\"too large"
    Then both chunks are returned

  Scenario: the parts of an identifier are not words next to each other
    Given another chunk saying "set retry_policy first, then the client"
    When I search it in bm25 mode for "\"policy first\""
    Then no chunk is returned
    When I search it in bm25 mode for "\"retry_policy first\""
    Then the third chunk is returned

  Scenario Outline: every search tool honours quotes as the REST search does
    When an agent calls "<tool>" on it for "\"too large\""
    Then the agent reads the first chunk and not the second

    Examples:
      | tool            |
      | search_docs     |
      | search_all_docs |
      | query-docs      |
