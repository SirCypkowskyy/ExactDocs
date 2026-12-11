Feature: The agent benchmark compares documentation arms
  As a maintainer telling users whether a documentation tool helps their coding agent
  I want the same model to answer the golden set with no documentation, with ExactDocs, with Context7 and with Grounded Docs
  So that the gain in accuracy is weighed against the time and tokens it costs, tool against tool

  Background:
    Given a golden set with answerable and unanswerable questions
    And scripted agent models, one of them thinking, and a scripted judge

  Scenario: The same model answers the golden set with each documentation arm
    When the agent benchmark runs the arms "none", "exactdocs", "context7" and "grounded-docs"
    Then each arm gets the same prompt, the same usage limits and only its own tools
    And the instructions of the arms differ only in the sentence about the documentation tool
    And the report gives accuracy per arm, question kind and project, with intervals
    And each arm is compared with "none" and with "exactdocs" by a paired test

  Scenario: The cost of each arm is measured
    When the agent benchmark runs the arms "none", "exactdocs", "context7" and "grounded-docs"
    Then the report gives, per arm, the wall time per question, the input tokens and the output tokens including thinking, each as mean, p50 and p95 with an interval
    And the thinking tokens on their own where the model returns its thinking, marked estimated, and as not returned where it does not
    And a model without a price costs nothing known rather than zero
    And each arm's time and tokens are compared with the "none" arm on the same cases

  Scenario: The judge does not know the arm
    Given an answer that names ExactDocs and its tools
    When the answer is judged
    Then the judge sees the case and the answer only, with tool and product names removed

  Scenario: A right, brief answer is not a miss
    Given a case whose facts include one its question does not ask for, and its docs at the pinned commit
    When a brief answer stating only what the question asks is judged
    Then it is graded correct, and the fact it left out lowers only its completeness
    And the judge sees the answering section's text as the pinned version has it

  Scenario: A provider failure is not a wrong answer
    Given the provider fails on one question
    When the agent benchmark runs the arms "none" and "exactdocs"
    Then that question is graded as an error in both arms and left out of the accuracy and the paired tests
    And a resumed run asks only that question again

  Scenario: A change to what the tools return is measured before it ships
    When the agent benchmark runs the "exactdocs" arm as shipped and with the shape "full100+few"
    Then the shaped configuration is compared with the shipped one on the same questions
    And the comparison covers accuracy, tool calls, the tokens of the tool results and the input tokens
