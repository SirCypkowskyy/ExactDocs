"""reStructuredText (Sphinx) articles, converted to the Markdown the chunker and the reader take.

docutils parses the file; no Sphinx build runs, nothing is executed and nothing is fetched. The
document tree is written out as CommonMark (plus tables and GitHub alerts), so chunking, heading
paths, anchors, code languages, search, the outline and ``read_article`` work as for Markdown:

- sections become ``#`` headings by their nesting, whatever adornment style each level uses;
- paragraphs, lists, definition and field lists, block quotes, tables, images, footnotes;
- ``code-block`` / ``sourcecode`` / ``code`` / ``::`` / doctest blocks become fenced code with
  their language (``highlight`` and ``conf.py``'s ``highlight_language`` for ``::`` blocks);
- ``include`` and ``literalinclude`` read other files of the repository through
  ``IncludedFiles`` (relative to the article's folder, ``/x`` from the source root, the folder of
  the nearest ``conf.py``), at most ``MAX_INCLUDE_DEPTH`` deep;
- admonitions (``note``, ``warning``, ``seealso``, ``versionadded``, ``deprecated``...) become
  GitHub alerts; ``toctree``, ``index`` and other directives with nothing to read are dropped;
- ``:ref:`` (a link when the label is in the same file), ``:doc:`` (a link to the ``.rst``
  file), ``:class:``, ``:func:``, ``:meth:`` and the other object roles (code), substitutions;
- an unknown directive keeps its argument and content as text, an unknown role its text as code,
  and each is named in the article's problems.

The directives and roles are registered with docutils once, process-wide (docutils keeps them in
module registries); they read the conversion's context from the document's settings, so
conversions in several threads do not share state. The limit on tables is set there too: a table
that would grow far beyond its source is kept as text, with a problem.
"""

from exactdocs.ingestion.adapters.driven.markup.restructuredtext.converter import (
    RestructuredTextConverter,
)

__all__ = ["RestructuredTextConverter"]
