Feature: Operators limit retrieval modes per role and group, and accounts pick their own
  As an operator of a shared instance, and as someone who searches on it
  I want to say which modes an account role or a group may use, and to pick my own default
  So that model calls are spent where they should be, and every setting shows what can be chosen

  Background:
    Given ExactDocs is running with the fixture docs repository imported at "v1.3.0" and "v1.4.0"

  Scenario: An operator limits a group to full-text search
    Given the instance mode is "bm25" and the library's mode is "hybrid"
    And the group "contractors" may use "bm25" only
    And "bob" is a member of the group "contractors" and a viewer of the library
    When "bob"'s token searches with mode "hybrid" over REST and over MCP
    Then both searches are refused, naming "bm25" as the modes the account may use
    And "bob"'s search without a mode runs "bm25", the library's mode not being allowed
    And the mode argument of "bob"'s search tools names "bm25" only

  Scenario: An account outside the group keeps every mode
    Given the instance mode is "bm25" and the library's mode is "hybrid"
    And the group "contractors" may use "bm25" only
    And "alice" is a viewer of "/fixture/docs-repo"
    Then "alice"'s searches without a mode run "hybrid" in the web UI and through a token

  Scenario: An account picks its own default
    Given the instance mode is "bm25" and an embedding model is configured
    And the role "user" may use "bm25" and "hybrid"
    And "bob" is a viewer of "/fixture/docs-repo"
    When "bob" sets "hybrid" as the mode in the account settings
    Then "bob"'s searches without a mode run "hybrid" in the web UI and through a token
    And "bob" cannot set "vector", which the account may not use

  Scenario: A mode that cannot run is not offered
    Given "bob" is a viewer of "/fixture/docs-repo"
    When "bob" and the operator open every mode setting
    Then each shows "bm25" as the only mode that can run
    And "vector" and "hybrid" need the "embedding" role, "agentic" the "llm" role and "hybrid_hyde" both

  Scenario: Every mode setting explains the choice
    When someone opens a mode setting in the web UI
    Then each mode is explained in every language: what it does, when it helps, what it costs and what the benchmark recommends
    And every explanation links to a page of the documentation that exists
