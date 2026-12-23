Feature: DocBook XML documentation imports like Markdown
  As an operator adding a project documented in DocBook XML (PostgreSQL's doc/src/sgml)
  I want its chapters and reference pages imported with their sections, code and tables
  So that agents search, outline and read them as they do Markdown articles

  Background:
    Given ExactDocs imports the fixture docs repository
    And the fixture repository is a private copy
    And a branch "docbook" adds the fixture DocBook documentation

  Scenario: A DocBook documentation set imports like Markdown
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the articles of "docbook" below "doc/" are "doc/src/sgml/acme.sgml, doc/src/sgml/ref/create_rule.sgml, doc/src/sgml/rowsecurity.sgml"
    And the article "doc/src/sgml/rowsecurity.sgml" of "docbook" is titled "Row Guards"
    And its outline lists "Row Guards", "Enabling Row Guards" and "Guard Modes", in that order
    And a search of "docbook" for "audit mode logs every access" finds the section "Row Guards > Enabling Row Guards > Guard Modes" of "doc/src/sgml/rowsecurity.sgml"

  Scenario: DocBook constructs are handled, not dumped as text
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the article "doc/src/sgml/rowsecurity.sgml" of "docbook" reads as Markdown:
      | what                                         | text                                                       |
      | a command is code                            | `ALTER TABLE ... ENABLE ROW GUARDS`                         |
      | a program listing is code, kept exactly      | SELECT * FROM accounts WHERE owner = current_user && balance > 0; |
      | an HTML character entity is its character    | sees—per table                                             |
      | a note is an alert                           | > [!NOTE]                                                  |
      | a table is a pipe table                      | \| `audit` \| Rows are shown and every access is logged. \| |
      | a cross reference links the section          | [Enabling Row Guards](#enabling-row-guards)                |
      | one to another file shows its id             | created with sql-createrule                                |
      | an undefined entity stays as written         | Version \&acmeversion; added                               |
    And the article "doc/src/sgml/rowsecurity.sgml" of "docbook" does not contain "indexterm"
    And the article "doc/src/sgml/ref/create_rule.sgml" of "docbook" reads as Markdown:
      | what                                  | text                                              |
      | the reference page is titled          | # CREATE GUARD                                    |
      | its name and purpose follow           | CREATE GUARD — define a new row guard for a table |
      | its synopsis is code                  | USING ( condition )                               |
      | a parameter list names each parameter | ***condition***: A boolean expression             |

  Scenario: Entities another file defines are named, and files of declarations are skipped
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the job lists "doc/src/sgml/rowsecurity.sgml" as imported with a markup problem naming "undefined entities" and "acmeversion"
    And the job skips "doc/src/sgml/filelist.sgml" because "not DocBook: no root element"
    And the article "doc/src/sgml/acme.sgml" of "docbook" is titled "Acme Database Documentation"

  Scenario: An .xml file is read as DocBook only when a path names .xml, and skipped when it is none
    When "docbook" is added with the paths "doc/**/*.xml" excluding ""
    Then the articles of "docbook" below "doc/" are "doc/xml/guide.xml"
    And the article "doc/xml/guide.xml" of "docbook" is titled "Acme Quick Start"
    And the job skips "doc/xml/pom.xml" because "not DocBook: root element <project>"

  Scenario: A folder path does not take .xml files
    When "docbook" is added with the paths "doc/" excluding ""
    Then the articles of "docbook" below "doc/" are "doc/src/sgml/acme.sgml, doc/src/sgml/ref/create_rule.sgml, doc/src/sgml/rowsecurity.sgml"
