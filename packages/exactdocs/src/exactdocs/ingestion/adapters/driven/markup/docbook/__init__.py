"""DocBook XML articles, converted to the Markdown the chunker and the reader take (#753).

Nothing is executed and nothing is fetched. The DOCTYPE is cut out before the XML parser runs,
so the parser resolves no entity; the converter expands them itself (``_source``): the internal
entities the file's own DOCTYPE declares, and HTML's character entities (``&mdash;``). Others,
such as PostgreSQL's ``SYSTEM`` file entities in ``filelist.sgml``, stay as written, and so does
an entity declared in another file (``&zwsp;`` in ``postgres.sgml``). A file whose root element is
not DocBook's (``pom.xml``, an SVG image) is skipped with that reason; a file that is not
well-formed XML (SGML before PostgreSQL 11) is kept verbatim with a problem.

The writer then produces CommonMark (plus tables, footnotes and GitHub alerts):

- each titled section (``chapter``, ``sect1``...``sect5``, ``section``, ``refentry``,
  ``refsect1``...) becomes a heading one level below the section around it, so it cuts the
  chunks and makes the outline; a reference page's names and purpose follow its heading;
- program listings, screens and synopses become fenced code, kept exactly;
- ``command``, ``literal``, ``function``, ``varname`` and the other names one types become
  inline code; ``emphasis``, ``replaceable`` and ``firstterm`` italics;
- lists, lists of terms (``variablelist``, glossaries, Q and A), tables (spans not followed),
  admonitions as alerts, quotes, images and footnotes;
- a cross reference to a section of the same file links to its heading; one to another file
  shows its target's ``id``; index terms and remarks are dropped.
"""

from exactdocs.ingestion.adapters.driven.markup.docbook.converter import DocBookConverter

__all__ = ["DocBookConverter"]
