"""AsciiDoc articles, converted to the Markdown the chunker and the reader take (#752).

Nothing is executed and nothing is fetched: the file is read in two passes, as Asciidoctor does.

The preprocessor works line by line:

- ``include::path[]`` reads another file of the repository through ``IncludedFiles`` (relative
  to the including file, ``{attribute}`` references substituted), with its ``lines``, ``tag`` /
  ``tags``, ``leveloffset`` and ``indent`` options, at most ``MAX_INCLUDE_DEPTH`` deep; a file
  that cannot be read is named in the article and in its problems (``opts=optional``: silently);
- ``ifdef``, ``ifndef`` and ``ifeval`` keep or drop what they enclose;
- attribute entries (``:name: value``) are read in document order and ``{name}`` references are
  substituted in text, titles and blocks that ask for it (``subs="attributes+"``); an attribute
  that is not defined stays as written;
- comments (``//``, ``////``) are dropped.

The block parser then writes CommonMark (plus tables and GitHub alerts):

- section titles (``=`` ... ``======``, or ``#``) become ``#`` headings, so they cut the chunks
  and make the outline; the document header's author and revision lines are dropped;
- listing, literal, source and fenced blocks become fenced code in their language (``[source,
  java]``, ``:source-language:``); callout lists become numbered lists;
- admonitions (``NOTE:``, ``[WARNING]``, ``====`` blocks) become GitHub alerts; example,
  sidebar and open blocks their content, quote and verse blocks Markdown quotes;
- ``*`` / ``-`` / ``.`` lists (nested by marker), checklists and description lists;
- ``|===`` tables (and CSV ``,===`` / DSV ``:===``) become pipe tables, spanned cells empty; one
  that would grow far beyond its source is kept as text, with a problem;
- inline markup: bold, italic, monospace, highlights, passthroughs, links, ``<<xref>>`` and
  ``xref:`` (a link to a section of the article, or to the other ``.adoc`` file), images
  (``imagesdir``), keyboard, button and menu macros, footnotes; index terms and anchors drop.
"""

from exactdocs.ingestion.adapters.driven.markup.asciidoc.converter import AsciiDocConverter

__all__ = ["AsciiDocConverter"]
