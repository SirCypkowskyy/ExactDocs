"""``MarkdownChunker``: group sections into chunks within the configured sizes."""

import hashlib
import itertools
from collections.abc import Sequence

import markdown_it
from markdown_it import MarkdownIt

from exactdocs.ingestion import models
from exactdocs.ingestion.adapters.driven.markdown_chunker._parts import bound, split_section
from exactdocs.ingestion.adapters.driven.markdown_chunker._piece import Piece
from exactdocs.ingestion.adapters.driven.markdown_chunker._section import Section
from exactdocs.ingestion.adapters.driven.markdown_chunker._sections import cut_sections
from exactdocs.ingestion.constants._chunker import _LINE, DEFAULT_CHUNKER
from exactdocs.ingestion.errors import InvalidChunkingConfigError
from exactdocs.ingestion.models import ArticleChunk, ChunkHeading, ChunkingConfig, ParsedArticle

_markdown = MarkdownIt("commonmark").enable("table")
_markdown.block.ruler.before("paragraph", "admonition", models.admonition_block)


class MarkdownChunker:
    """The default ``Chunker`` (``markdown``): cuts at top-level headings, see ``ChunkingConfig``.

    Every top-level heading starts a section. Sections whose heading is deeper than the split
    level join the one before (their parent); a chunk longer than ``max_chars`` or
    ``max_section_chars`` is cut again at the sections it is made of; a section still longer than
    ``max_section_chars`` is split at its top-level blocks into parts as long as fit (a block
    longer than it is a part of its own); then chunks shorter than ``min_chars`` are merged with
    the next (the last with the one before) while the result stays within both bounds. The text
    before the first heading, and the first part of a split section, are never merged into the
    chunk before, so a split section's parts follow the chunk that starts it. A chunk is named
    after its first heading: a cut below the split level names the deeper heading, a merge keeps
    the first one's name, and every part of a split section keeps the section's heading path,
    anchor and occurrence index and is numbered by ``part``, so splitting a section changes no
    other section's identity. Each chunk records every heading it holds
    (``ArticleChunk.headings``), the one it is named after first; a part after the first holds
    none of its own.
    """

    def __init__(self, config: ChunkingConfig | None = None) -> None:
        """Cut with ``config``.

        Args:
            config: The chunking settings; None for the defaults.
        """
        self._config = config or ChunkingConfig()

    @property
    def config_hash(self) -> str:
        """Hash of the config, the parser and chunker versions and the markdown-it version."""
        return models.chunking_config_hash(
            self._config, f"markdown-it-py {markdown_it.__version__}"
        )

    def configured(self, config: ChunkingConfig) -> MarkdownChunker:
        """Return a chunker that cuts with ``config``; see the ``Chunker`` port.

        Args:
            config: A library's chunking settings.

        Returns:
            A new chunker; this one is unchanged.

        Raises:
            InvalidChunkingConfigError: ``config`` names a chunker other than ``markdown``.
        """
        if config.chunker != DEFAULT_CHUNKER:
            reason = f"unsupported chunker {config.chunker!r}"
            raise InvalidChunkingConfigError(reason)
        return MarkdownChunker(config)

    def chunk(self, article: ParsedArticle) -> Sequence[ArticleChunk]:
        """Cut ``article`` at its headings; see the ``Chunker`` port.

        Args:
            article: The parsed article; its body is what is cut.

        Returns:
            The chunks in order; their contents add up to the body.
        """
        body = article.body
        lines = _LINE.findall(body)
        skip = 0  # broken front matter stays in the body, but is not Markdown to cut at
        if any(p.startswith("malformed front matter") for p in article.problems):
            skip = len(_LINE.findall(body[: models.malformed_front_matter_length(body)]))
        sections = cut_sections(_markdown.parse(body), len(lines), skip)
        offsets = list(itertools.accumulate((len(line) for line in lines), initial=0))
        for section in sections:
            section.size = offsets[section.end] - offsets[section.start]
        seen: dict[tuple[str, ...], int] = {}
        chunks = []
        blank = ""  # blank text before the first heading rides along with that heading's chunk
        for piece in self._pieces(sections, offsets):
            content = blank + "".join(lines[piece.first.start : piece.sections[-1].end])
            blank = ""
            if not content.strip():
                blank = content
                continue
            path = piece.first.path
            if piece.first.part:  # a later part of the section the last occurrence started
                occurrence = seen.get(path, 1) - 1
            else:
                occurrence = seen.get(path, 0)
                seen[path] = occurrence + 1
            languages = dict.fromkeys(lang for s in piece.sections for lang in s.languages)
            chunks.append(
                ArticleChunk(
                    heading_path=path,
                    occurrence_index=occurrence,
                    part=piece.first.part,
                    position=len(chunks),
                    content=content,
                    content_hash=hashlib.sha256(content.encode()).hexdigest(),
                    anchor=piece.first.anchor,
                    code_languages=tuple(languages),
                    headings=tuple(
                        ChunkHeading(
                            heading_path=s.path, anchor=s.anchor, starts_chunk=s is piece.first
                        )
                        for s in piece.sections
                        if s.level  # the text before the first heading has none
                        and not s.part  # nor a part after the first of a split section
                    ),
                )
            )
        if blank and not chunks:  # a body of whitespace only is still one (unaddressed) chunk
            chunks.append(
                ArticleChunk(
                    heading_path=(),
                    occurrence_index=0,
                    position=0,
                    content=blank,
                    content_hash=hashlib.sha256(blank.encode()).hexdigest(),
                    anchor="",
                    headings=(),
                )
            )
        return tuple(chunks)

    def _pieces(self, sections: list[Section], offsets: list[int]) -> list[Piece]:
        """Group the sections by split level, cut what is too long, merge what is too short.

        Args:
            sections: Every top-level section of the body, in order.
            offsets: Characters before each line of the body, and the body's length last.

        Returns:
            The pieces that become chunks, in order.
        """
        config = self._config
        limit = bound(config.max_chars, config.max_section_chars)
        grouped: list[Piece] = []
        for section in sections:
            if grouped and section.level > config.split_depth:
                grouped[-1].add(Piece(sections=[section], size=section.size))
            else:
                grouped.append(Piece(sections=[section], size=section.size))
        pieces: list[Piece] = []
        for piece in grouped:
            if limit is None or piece.size <= limit:
                pieces.append(piece)
                continue
            cut: list[Piece] = []
            for section in piece.sections:
                if cut and cut[-1].size + section.size <= limit:
                    cut[-1].add(Piece(sections=[section], size=section.size))
                else:
                    cut.append(Piece(sections=[section], size=section.size))
            pieces.extend(cut)
        ceiling = config.max_section_chars
        if ceiling is not None:  # a piece still too long is one section: split it at its blocks
            pieces = [
                part
                for piece in pieces
                for part in (
                    split_section(piece.first, ceiling, offsets)
                    if piece.size > ceiling
                    else [piece]
                )
            ]
        return self._merged(pieces) if config.min_chars else pieces

    def _merged(self, pieces: list[Piece]) -> list[Piece]:
        """Merge pieces under ``min_chars`` with the next one, the last with the one before.

        Args:
            pieces: The pieces after grouping and cutting.

        Returns:
            The pieces after merging, in order.
        """
        config = self._config
        limit = bound(config.max_chars, config.max_section_chars)

        def fits(a: Piece, b: Piece) -> bool:
            """Tell whether two pieces together stay within ``max_chars`` and ``max_section_chars``.

            Args:
                a: The first piece.
                b: The piece after it.

            Returns:
                True when there is no bound or their sizes add up to at most the smaller one.
            """
            return limit is None or a.size + b.size <= limit

        merged: list[Piece] = []
        for piece in pieces:
            last = merged[-1] if merged else None
            if (
                last is not None
                and last.first.level  # the text before the first heading stays on its own
                and not piece.opens_split_section  # its parts take its identity: keep it a chunk
                and last.size < config.min_chars
                and fits(last, piece)
            ):
                last.add(piece)
            else:
                merged.append(piece)
        if len(merged) > 1:
            tail, before = merged[-1], merged[-2]
            if (
                tail.size < config.min_chars
                and before.first.level
                and not tail.opens_split_section
                and fits(before, tail)
            ):
                before.add(merged.pop())
        return merged
