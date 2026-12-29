Feature: An import publishes a complete version or nothing
  As an AI coding agent
  I want a version to appear all at once, with the commit it was imported from
  So that I never read half of a version, and a failed import never hides what was served before

  Background:
    Given ExactDocs imports the fixture docs repository

  Scenario: An import publishes the whole version at once
    When "docs/" of the fixture repository at "v1.3.0" is imported
    Then the import succeeds and reports every file as processed
    And "/fixture/docs-repo/v1.3.0" lists every selected article
    And every article and chunk carries the commit SHA of "v1.3.0"

  Scenario: One bad file does not fail the import
    When "docs/" of the fixture repository at "v1.3.0" is imported
    Then the import succeeds
    And the job lists these skipped files:
      | path                        | code        | reason                              |
      | docs/legacy/binary.md       | binary      | binary file                         |
      | docs/legacy/undecodable.md  | undecodable | not text in any supported encoding  |
      | docs/reference/oversized.md | too_large   | larger than 2097152 bytes           |

  Scenario: A file that cannot be cut into chunks does not fail the import
    Given the chunker cannot cut "docs/guide/auth.md"
    When "docs/" of the fixture repository at "v1.3.0" is imported
    Then the import succeeds
    And the job lists "docs/guide/auth.md" as a file that could not be parsed
    And "/fixture/docs-repo/v1.3.0" has no article "docs/guide/auth.md"
    And "/fixture/docs-repo/v1.3.0" has the article "docs/guide/setup.md"

  Scenario: A Latin-1 file is decoded, not skipped
    When "docs/" of the fixture repository at "v1.3.0" is imported
    Then the article "docs/legacy/latin1.md" of "/fixture/docs-repo/v1.3.0" keeps its accented characters

  Scenario: A failed import leaves the previous state served
    Given "/fixture/docs-repo/next" is imported
    When a re-import of "next" fails before activation
    Then "/fixture/docs-repo/next" still serves the previous commit

  Scenario: Versions stay apart
    Given "/fixture/docs-repo/v1.3.0" is imported
    When "docs/" of the fixture repository at "v1.4.0" is imported
    Then "/fixture/docs-repo/v1.4.0" has the article "docs/guide/resilience.md"
    And "/fixture/docs-repo/v1.3.0" has no article "docs/guide/resilience.md"

  Scenario: Re-importing a commit changes nothing
    Given "/fixture/docs-repo/v1.3.0" is imported
    When "v1.3.0" is imported again
    Then "/fixture/docs-repo/v1.3.0" lists the same articles and chunks as before

  Scenario: An unexpanded Markdown include is a visible markup problem
    Given branch "include-warning" adds "docs/guide/include.md" with an unexpanded Markdown include ".tmp_examples/models_recursive.md"
    When "docs/guide/include.md" of the fixture repository at "include-warning" is imported
    Then the import succeeds
    And the job lists "docs/guide/include.md" as imported with a markup problem naming ".tmp_examples/models_recursive.md" and "unexpanded Markdown include"
    And "/fixture/docs-repo/include-warning" has the article "docs/guide/include.md"

  Scenario: A DocFX include is replaced by the file it names
    Given branch "docfx" adds "docs/guide/keys.md" with a DocFX include of "docs/includes/steps.md" that says "Rotate the key twice."
    When "docs/" of the fixture repository at "docfx" is imported
    Then the import succeeds
    And the job lists no problem for "docs/guide/keys.md"
    And the article "docs/guide/keys.md" of "docfx" holds "Rotate the key twice." once and no include directive

  Scenario Outline: A DocFX include of a file outside the selected paths is reported
    Given branch "<branch>" adds "docs/guide/keys.md" with a DocFX include of "<file>" that says "Rotate the key twice."
    When "docs/" of the fixture repository at "<branch>" is imported
    Then the import succeeds
    And the job lists "docs/guide/keys.md" as imported with a markup problem naming "<file>" and "not among the imported files"
    And "/fixture/docs-repo/<branch>" has the article "docs/guide/keys.md"

    Examples:
      | branch       | file            |
      | docfx-lost   | shared/steps.md |
      | docfx-readme | README.md       |

  Scenario Outline: A literal include directive in <markup> prose is text, not a Markdown include
    Given branch "<branch>" adds "<path>" whose prose holds the literal text "{!snippet.md!}"
    When "<path>" of the fixture repository at "<branch>" is imported
    Then the import succeeds
    And the job lists no problem for "<path>"
    And "/fixture/docs-repo/<branch>" has the article "<path>"

    Examples:
      | markup           | branch       | path                   |
      | reStructuredText | literal-rst  | docs/guide/syntax.rst  |
      | AsciiDoc         | literal-adoc | docs/guide/syntax.adoc |

  Scenario: Exclusions win over inclusions
    When "docs/**" of the fixture repository at "v1.3.0" is imported excluding "docs/archive/**"
    Then "/fixture/docs-repo/v1.3.0" has no article "docs/archive/old-release.md"
    And "/fixture/docs-repo/v1.3.0" has the article "docs/guide/auth.md"

  Scenario: Front-matter and path-rule tags combine
    When "docs/**" of the fixture repository at "v1.3.0" is imported with the tag rule "docs/api/** -> api"
    Then the article "docs/api/auth.md" of "/fixture/docs-repo/v1.3.0" is tagged "api" and "auth"
