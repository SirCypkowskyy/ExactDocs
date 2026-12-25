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
    And the article "doc/src/sgml/rowsecurity.sgml" of "docbook" does not contain "indexterm"
    And the article "doc/src/sgml/ref/create_rule.sgml" of "docbook" reads as Markdown:
      | what                                  | text                                              |
      | the reference page is titled          | # CREATE GUARD                                    |
      | its name and purpose follow           | CREATE GUARD — define a new row guard for a table |
      | its synopsis is code                  | USING ( condition )                               |
      | a parameter list names each parameter | ***condition***: A boolean expression             |

  Scenario: Entities the book declares are expanded in its chapters
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the article "doc/src/sgml/rowsecurity.sgml" of "docbook" reads as Markdown:
      | what                                          | text                                    |
      | one the book's DOCTYPE and its files declare  | Version 18.1 of Acme Database added     |
      | one no imported file declares stays as written | not in the \&nowhere; edition          |
    And the article "doc/src/sgml/ref/create_rule.sgml" of "docbook" reads as Markdown:
      | what                                   | text                                          |
      | a page in a folder below the book's too | what Acme Database 18 does with the other rows |
    And the job lists "doc/src/sgml/rowsecurity.sgml" as imported with a markup problem naming "undefined entities" and "nowhere"
    And no markup problem of the job names "acmeversion"

  Scenario: The book's declaration files are read only when the paths select them
    When "docbook" is added with the paths "doc/src/sgml/**" excluding "doc/src/sgml/version.sgml"
    Then the article "doc/src/sgml/rowsecurity.sgml" of "docbook" reads as Markdown:
      | what                                 | text                                         |
      | the file's entity stays as written   | Version \&acmeversion; of Acme Database added |
    And the job lists "doc/src/sgml/rowsecurity.sgml" as imported with a markup problem naming "undefined entities" and "acmeversion"

  Scenario: A cross reference to another file shows its target's title and links to it
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the article "doc/src/sgml/rowsecurity.sgml" of "docbook" reads as Markdown:
      | what                                         | text                                                       |
      | a reference page's title, linked             | created with [CREATE GUARD](ref/create_rule.sgml#create-guard) |
      | an element's label, linked to its section    | needs a [guard condition](ref/create_rule.sgml#parameters) |
      | an id no imported file has is kept           | and guard-sets do not                                      |
    And the article "doc/src/sgml/ref/create_rule.sgml" of "docbook" reads as Markdown:
      | what                              | text                                             |
      | a section of a file a folder up   | See [Guard Modes](../rowsecurity.sgml#guard-modes) |

  Scenario: A table cell that spans columns stays in its columns
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the article "doc/src/sgml/rowsecurity.sgml" of "docbook" reads as Markdown:
      | what                                          | text                                             |
      | a cell over two columns is in the first       | \| Command \| Rows checked \|  \| Logged \|       |
      | a cell over two rows leaves the second empty  | \|  \| Old \| New \|  \|                          |
      | the column after a spanned one is not shifted | \| `MERGE` \| as its actions[^1] \|  \| no \|     |
      | the footnote both cells name is written once  | [^1]: Not for the owner.                         |

  Scenario: A listing's language cannot end its code fence, and a DocBook 5 id is linked
    When "docbook" is added with the paths "doc/**/*.xml" excluding ""
    Then the code block of "doc/xml/guide.xml" of "docbook" is, whole:
      """
      acme --install
      # then start it
      """
    And the article "doc/xml/guide.xml" of "docbook" reads as Markdown:
      | what                                 | text                                       |
      | an xref to an xml:id is its section  | See [Installing Acme](#installing-acme).   |

  Scenario: Files of declarations are skipped
    When "docbook" is added with the paths "doc/src/sgml/**" excluding ""
    Then the job skips "doc/src/sgml/filelist.sgml" because "not DocBook: no root element"
    And the job skips "doc/src/sgml/version.sgml" because "not DocBook: no root element"
    And the article "doc/src/sgml/acme.sgml" of "docbook" is titled "Acme Database Documentation"

  Scenario: An .xml file is read as DocBook only when a path names .xml, and skipped when it is none
    When "docbook" is added with the paths "doc/**/*.xml" excluding ""
    Then the articles of "docbook" below "doc/" are "doc/xml/guide.xml"
    And the article "doc/xml/guide.xml" of "docbook" is titled "Acme Quick Start"
    And the job skips "doc/xml/pom.xml" because "not DocBook: root element <project>"

  Scenario: A folder path does not take .xml files
    When "docbook" is added with the paths "doc/" excluding ""
    Then the articles of "docbook" below "doc/" are "doc/src/sgml/acme.sgml, doc/src/sgml/ref/create_rule.sgml, doc/src/sgml/rowsecurity.sgml"
