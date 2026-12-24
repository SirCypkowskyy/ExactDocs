"""Heading-based chunker on markdown-it-py, which the article parser already uses.

Chonkie (named in the issue) was not used: its Markdown recipe downloads rules from the Hugging
Face Hub, and its ``MarkdownChef`` mis-detects fences inside block quotes. Chunks are cut only at
top-level headings, or between top-level blocks of a section too long for ``max_section_chars``,
so a fence, table or any other block can never be split. Nor is an MDX component or a block HTML
element that holds blank lines (``<Tabs>`` ... ``</Tabs>``): CommonMark ends an HTML block at a
blank line, so the chunker counts the open tags itself and cuts nowhere while one is open.

A MkDocs admonition (``!!! note "Title"`` and its body indented four spaces) is one block whose
body is parsed as Markdown, so it is never split and its fences name their languages; CommonMark
alone reads the body as an indented code block (#769). The text itself is never changed.

A link reference definition (``[x]: https://...``) is a block like any other: a cut can leave it
in another chunk than the text that uses it, as a cut at a heading always could.
"""

from exactdocs.ingestion.adapters.driven.markdown_chunker._chunker import MarkdownChunker

__all__ = ["MarkdownChunker"]
