Feature: A cross-encoder reranker reorders the top candidates
  As an operator and an AI agent
  I want a reranker endpoint to reorder the best candidates of a search
  So that agents read the right section first, and a reranker outage never breaks search

  Background:
    Given ExactDocs is running with the fixture docs repository imported at "v1.3.0" and "v1.4.0"

  Scenario: A reranker timeout never fails the search
    Given a reranker endpoint that times out
    When an agent searches "how do I retry failed calls"
    Then results arrive in the unreranked order with "reranked: false" and a fallback reason

  Scenario: Reranking reorders the top candidates
    Given a reranker is configured
    When an agent searches "how do I retry failed calls"
    Then the result says "reranked: true" and the candidates are ordered by the reranker's score
    And the reranker was sent the query and the candidates' chunk text only

  Scenario: A reranked search returns its best three results unless asked for more
    Given a reranker is configured
    When an agent searches "how do I retry failed calls" without a limit
    Then the result says "reranked: true" and holds 3 results
    When an agent searches "how do I retry failed calls" asking for 8 results
    Then the result says "reranked: true" and holds 8 results

  Scenario: A TEI reranker reorders the top candidates
    Given a TEI reranker is configured
    When an agent searches "how do I retry failed calls"
    Then the result says "reranked: true" and the candidates are ordered by the reranker's score

  Scenario: A library reranks its own number of candidates
    Given a reranker is configured
    And the admin sets the library's rerank top N to 3
    When an agent searches "how do I retry failed calls"
    Then the result says "reranked: true" and only the top 3 candidates were sent to the reranker

  Scenario: A reranked search says when nothing matches well
    Given a reranker with a measured threshold that scores every candidate under it
    When an agent searches "how do I retry failed calls"
    Then the result says the best match is weak
    And the results are still returned

  Scenario: A reranked search whose best match clears the threshold says so
    Given a reranker with a measured threshold is configured
    When an agent searches "how do I retry failed calls"
    Then the result says the best match is not weak

  Scenario: Without a measured threshold a search says nothing about how well it matched
    Given a reranker is configured
    When an agent searches "how do I retry failed calls"
    Then the result says nothing about how well it matched
