Feature: The default search's failures are read, and a variant is scored on questions it was not tuned on
  As a maintainer looking for what raises the benchmark's numbers
  I want every question the default search fails to carry a cause, and the golden set split in two
  So that a fix is aimed at what fails and its gain is not a fit to the questions it was tuned on

  Scenario: Every miss has a cause
    Given the retrieval run of BM25 at default whose failures were read
    When the questions it did not answer first are read
    Then each one is assigned one cause from a fixed list
    And the report counts the causes per question kind and project

  Scenario: A candidate is tuned on one part of the golden set and reported on the other
    Given a golden corpus with an answerable and an unanswerable question
    And the golden set split once into a tuning part and a held-out part, by a recorded seed
    When the retrieval benchmark runs on the held-out part
    Then only the held-out questions are asked
    And the report names the part and the cases it asked
