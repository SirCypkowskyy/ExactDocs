# Fixture DocBook documentation

A small, fictional DocBook XML documentation set ("Acme Database", row security and one SQL
command), laid out like PostgreSQL's `doc/src/sgml` (#753). The content is original. Tests copy
`doc/` into a branch of a private copy of the fixture docs repository
(`features/steps/docbook_steps.py`), next to its Markdown `docs/`.

| Need | Where |
|---|---|
| the book: a DOCTYPE with internal entities, parameter entities and `SYSTEM` file entities | `doc/src/sgml/acme.sgml` |
| a file of entity declarations only (skipped: no root element) | `doc/src/sgml/filelist.sgml` |
| a chapter without a DOCTYPE: `sect1`/`sect2`, `programlisting`, inline names, a `note`, a `table`, an `xref` in the file and one to another file, HTML character entities, an undefined entity | `doc/src/sgml/rowsecurity.sgml` |
| a reference page: `refnamediv`, `refsynopsisdiv` with a `synopsis`, `refsect1`, a `variablelist` | `doc/src/sgml/ref/create_rule.sgml` |
| DocBook 5 with a namespace, taken only when a path names `.xml` | `doc/xml/guide.xml` |
| an `.xml` file that is no DocBook (skipped with its root element) | `doc/xml/pom.xml` |
