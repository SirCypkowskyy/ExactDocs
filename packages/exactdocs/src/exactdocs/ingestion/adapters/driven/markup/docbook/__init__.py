"""DocBook XML articles, converted to the Markdown the chunker and the reader take (#753).

Nothing is executed and nothing is fetched. The DOCTYPE is cut out before the XML parser runs,
so the parser resolves no entity; the converter expands them itself (``_source``): the internal
entities the file's own DOCTYPE declares, those another file of the version declares (``&zwsp;`` in
``postgres.sgml``), and HTML's character entities (``&mdash;``). Others, such as PostgreSQL's
``SYSTEM`` file entities in ``filelist.sgml``, stay as written. A file whose root element is
not DocBook's (``pom.xml``, an SVG image) is skipped with that reason; a file that is not
well-formed XML (SGML before PostgreSQL 11) is kept verbatim with a problem.

The writer then produces CommonMark (plus tables, footnotes and GitHub alerts):

- each titled section (``chapter``, ``sect1``...``sect5``, ``section``, ``refentry``,
  ``refsect1``...) becomes a heading one level below the section around it, so it cuts the
  chunks and makes the outline; a reference page's names and purpose follow its heading;
- program listings, screens and synopses become fenced code, kept exactly;
- ``command``, ``literal``, ``function``, ``varname`` and the other names one types become
  inline code; ``emphasis``, ``replaceable`` and ``firstterm`` italics;
- lists, lists of terms (``variablelist``, glossaries, Q and A), tables (a cell's text is in the
  first column and row it spans, the others are empty), bibliographies, admonitions as alerts,
  quotes, images (or their text alternative) and footnotes;
- a cross reference shows its target's title and links to its section, in the same file or
  another one of the version; index terms and remarks are dropped.

What one file takes from another comes from an index of the version (``_index``), which
``DocBookIndexer`` builds before the files are converted.
"""

from exactdocs.ingestion.adapters.driven.markup.docbook.converter import DocBookConverter
from exactdocs.ingestion.adapters.driven.markup.docbook.indexer import DocBookIndexer

__all__ = ["DocBookConverter", "DocBookIndexer"]
