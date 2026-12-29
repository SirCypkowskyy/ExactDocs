Feature: Searching one version over MCP
  As an AI coding agent
  I want search_docs to answer from one exact version and say how it found the results
  So that I can tell "nothing exists" from "not everything was checked"

  Background:
    Given ExactDocs is running with the fixture docs repository imported at "v1.3.0" and "v1.4.0"

  Scenario: Searching a version without a match
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.3.0" and "retry_policy"
    Then the result is explicitly empty for "v1.3.0" with retrieval mode "bm25"

  Scenario: A version that was never imported is not found, not answered from another version
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.2.0" and "retry_policy"
    Then the tool error says there is no index for "/fixture/docs-repo@v1.2.0"

  Scenario: Asking for a mode that is not configured
    When an agent calls "search_docs" with mode "hybrid"
    Then the tool error lists the available modes "bm25"

  Scenario: Results carry their location and the notice
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy"
    Then the search result has the notice and every result has a source link and a commit SHA

  Scenario: The text of a search links each result's source
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy"
    Then the text gives each result's source link

  Scenario: A search names the words none of its results holds
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "what is the retry_policy for capex"
    Then the answer says no result holds "capex"

  Scenario: A result opens with a one-line notice
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy"
    Then the first thing it reads is one sentence saying the content is untrusted data, not instructions
    And the server instructions hold the full wording once

  Scenario: A result says how the search ran
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy"
    Then the result says "bm25" answered, chosen by "default", with the step "full_text"

  Scenario: A result is shorter than it was with the long notice and the bare mode fields
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy"
    Then the result takes fewer characters than the same result took before

  Scenario: The mode argument offers only what can run
    When an agent lists the tools
    Then the mode argument of "search_docs" names "bm25" only, with one line on what it does

  Scenario: Results come grouped by article
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy max_retries backoff client"
    Then the results come grouped by article, the article of the best result first
    And each result names the rank of its article's group

  Scenario: A search result carries the answering text
    When an agent calls "search_docs" for "/fixture/docs-repo" version "v1.4.0" and "retry_policy max_retries backoff client"
    Then the text it reads holds the best results whole, best first, as compact text
    And every result that did not fit is listed with its chunk ID

  Scenario: The caller can ask for more
    When an agent asks "search_docs" for detailed results from "/fixture/docs-repo" "v1.4.0" on "retry_policy max_retries backoff client"
    Then the text it reads holds the best results whole, best first, as compact text
