Feature: AsciiDoc documentation imports like Markdown
  As an operator adding a project documented in AsciiDoc (Keycloak, Spring, Hibernate, Quarkus)
  I want its .adoc articles imported with their sections, code, tables and admonitions
  So that agents search, outline and read them as they do Markdown articles

  Background:
    Given ExactDocs imports the fixture docs repository
    And the fixture repository is a private copy
    And a branch "asciidoc" adds the fixture AsciiDoc documentation

  Scenario: An AsciiDoc documentation set imports like Markdown
    When "asciidoc" is added with the paths "guide/" excluding ""
    Then every AsciiDoc article of the fixture documentation is an article of "asciidoc"
    And the article "guide/server/tls.adoc" of "asciidoc" is titled "Configuring TLS for Acme Server"
    And its outline lists "Configuring TLS for Acme Server", "Keystores", "Keystore formats", "Configuring the keystore in code" and "Truststores", in that order
    And a search of "asciidoc" for "PKCS12 keystores" finds the section "Configuring TLS for Acme Server > Keystores > Keystore formats" of "guide/server/tls.adoc"

  Scenario: AsciiDoc constructs are handled, not dumped as text
    When "asciidoc" is added with the paths "guide/" excluding ""
    Then the article "guide/server/tls.adoc" of "asciidoc" reads as Markdown:
      | what                                              | text                                                   |
      | an attribute from an included file is substituted | Acme Server 4.2 serves HTTPS                           |
      | an undefined attribute stays as written           | Values such as {not_defined} are shown as written.     |
      | ifeval keeps what is true                         | Community builds read the keystore                     |
      | ifndef keeps what is not defined                  | No vault is needed for the community build.            |
      | an include is expanded                            | Acme Server reads PKCS12 and JKS keystores             |
      | a tagged include is code in its language          | ```java                                                |
      | the tagged region only                            | public void configure(Server server) {                 |
      | a listing that asks for attributes gets them      | # Acme Server 4.2                                      |
      | a code block keeps its language                   | ```bash                                                |
      | an admonition is an alert                         | > [!WARNING]                                           |
      | a table is a pipe table                           | \| Option \| Default \| Description \|                 |
      | a cell of one letter keeps it                     | \| d \| e \|                                           |
      | the cell after it has no style                    | \| f \| g \|                                           |
      | a cross reference links the section               | [the keystores](#keystores)                            |
    And the article "guide/server/tls.adoc" of "asciidoc" does not contain "Product-only"
    And the article "guide/server/tls.adoc" of "asciidoc" does not contain "include::"
    And the article "guide/server/index.adoc" of "asciidoc" reads as Markdown:
      | what                          | text                          |
      | xref links the other article  | [Configuring TLS](tls.adoc)   |

  Scenario: An include that cannot be read is named, and the rest is imported
    When "asciidoc" is added with the paths "guide/" excluding ""
    Then the job lists "guide/server/broken.adoc" as imported with a markup problem naming "include" and "partials/missing.adoc"
    And the article "guide/server/broken.adoc" of "asciidoc" reads as Markdown:
      | what                             | text                                             |
      | the article says what is missing | Not included: partials/missing.adoc              |
      | the rest is imported             | The rest of the guide is still here.             |

  Scenario: With no paths set, AsciiDoc files are imported beside Markdown
    When "asciidoc" is added without paths
    Then the articles of "asciidoc" below "guide/server/" are "guide/server/broken.adoc, guide/server/index.adoc, guide/server/partials/keystore-formats.adoc, guide/server/tls.adoc"
    And a search of "asciidoc" for "keystore password" finds an article below "guide/"
