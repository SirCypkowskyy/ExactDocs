# Fixture DocBook documentation

A small, fictional DocBook XML documentation set ("Acme Database", row security and one SQL
command), laid out like PostgreSQL's `doc/src/sgml` (#753). The content is original. Tests copy
`doc/` into a branch of a private copy of the fixture docs repository
(`features/steps/docbook_steps.py`), next to its Markdown `docs/`.

| Need | Where |
|---|---|
| the book: a DOCTYPE with internal entities, parameter entities and `SYSTEM` file entities | `doc/src/sgml/acme.sgml` |
| files of entity declarations only, read through the book's parameter entities (skipped as articles: no root element) | `doc/src/sgml/filelist.sgml`, `doc/src/sgml/version.sgml` |
| a chapter without a DOCTYPE: `sect1`/`sect2`, `programlisting`, inline names, a `note`, a `table`, an `xref` in the file, ones to another file and one to an id no file has, HTML character entities, entities the book declares, an undefined entity, a table whose cells span columns and rows, with a `footnote` and a `footnoteref` | `doc/src/sgml/rowsecurity.sgml` |
| a reference page: `refnamediv`, `refsynopsisdiv` with a `synopsis`, `refsect1`, a `variablelist` whose entry has an `xreflabel`, an `xref` to a chapter's section | `doc/src/sgml/ref/create_rule.sgml` |
| DocBook 5 with a namespace, taken only when a path names `.xml`: an `xml:id` with an `xref` to it, a `programlisting` whose `language` holds a line break | `doc/xml/guide.xml` |
| an `.xml` file that is no DocBook (skipped with its root element) | `doc/xml/pom.xml` |
