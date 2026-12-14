"""The sources file: its entries and JSON schema, the commands that plan and apply it."""

import unicodedata
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator

from exactdocs.ingestion.constants import (
    FULL_SHA,
    MAX_SOURCE_DESCRIPTION,
    MAX_SOURCE_REF,
    MAX_SOURCE_REFS,
    MAX_SOURCE_TITLE,
    MAX_SOURCES,
    MAX_TAG_RULES,
    SHORT_SHA,
    SOURCES_SCHEMA_DIALECT,
    SOURCES_SCHEMA_TITLE,
)
from exactdocs.ingestion.dtos._additions import ChunkingIn, TagRuleIn
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._repositories import CheckRepositoryCommand
from exactdocs.ingestion.dtos._settings import AutoSyncIn
from exactdocs.ingestion.errors import InvalidRepositoryUrlError
from exactdocs.ingestion.models import (
    RepositoryUrl,
)

# ---------------------------------------------------------------- the sources file (TEAM-02)

_SourceRef = Annotated[str, Field(min_length=1, max_length=MAX_SOURCE_REF)]


def _source_ref(ref: str) -> str:
    """Check one declared ref; a full commit SHA is spelled lower-case, as versions are.

    Args:
        ref: The ref as declared.

    Returns:
        The ref to compare with versions.

    Raises:
        ValueError: It is blank, has spaces or control characters, or is a short commit SHA.
    """
    if not ref.strip() or any(c.isspace() or not c.isprintable() for c in ref):
        message = "a ref has no spaces or control characters"
        raise ValueError(message)
    if FULL_SHA.fullmatch(ref):
        return ref.lower()
    if SHORT_SHA.fullmatch(ref):
        message = (
            f"{ref!r} looks like a short commit SHA: "
            "declare the full SHA (40 hex characters, 64 for SHA-256)"
        )
        raise ValueError(message)
    return ref


def _clean_text(text: str) -> str:
    r"""Drop control and format characters (zero-width, bidi, tags, escapes); keep \n and \t.

    Args:
        text: Text a user typed.

    Returns:
        The text without those characters.
    """
    return "".join(
        c for c in text if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Co", "Cs"}
    )


class SourceLibrary(Dto):
    """One library of a sources file. A setting left out is not managed: never compared or changed.

    `include_paths`, `exclude_paths` and `tag_rules` are compared as sets, after the server's
    normalization (a reordered list or a tag in other letter case is no change).
    """

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=CheckRepositoryCommand.model_fields["url"].description,
    )
    """The repository URL; its schema description is ``CheckRepositoryCommand.url``'s."""
    id: str | None = Field(
        default=None, min_length=1, max_length=200, pattern=r"^/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$"
    )
    """`/owner/repo`, any letter case; left out: the ID derived from `url`, as when a library is
    added.
    """
    refs: list[_SourceRef] = Field(min_length=1, max_length=MAX_SOURCE_REFS)
    """The versions to have: tags, branches or full commit SHAs (40 hex characters, or 64 in
    a SHA-256 repository; a short SHA is refused). The first one is imported when the library
    is created.
    """
    include_paths: list[str] | None = Field(default=None)
    """Folders, files or globs to import; empty: every `.md`/`.mdx`/`.rst`/`.adoc`/`.asciidoc`
    file (the repository's `context7.json` does not fill in a managed empty list). Left out: not
    managed.
    """
    exclude_paths: list[str] | None = Field(default=None)
    """Folders, files or globs to leave out; they win. Left out: not managed."""
    tag_rules: list[TagRuleIn] | None = Field(default=None, max_length=MAX_TAG_RULES)
    """Tags for articles by path, as a whole set. Left out: not managed."""
    chunking: ChunkingIn | None = Field(default=None)
    """How articles are cut into chunks. Left out: not managed."""
    auto_sync: AutoSyncIn | Literal[False] | None = Field(default=None)
    """The scheduled check, as a whole (what it leaves out takes its default); `false` turns it
    off. Left out: not managed.
    """
    title: str | None = Field(default=None, min_length=1, max_length=MAX_SOURCE_TITLE)
    """The library's title, on one line; stored like an edit by hand, so a later import keeps it.
    Left out: not managed, and the repository's README names the library.
    """
    description: str | None = Field(default=None, max_length=MAX_SOURCE_DESCRIPTION)
    """The library's description (empty: none); stored like an edit by hand, so a later import
    keeps it. Left out: not managed, and the repository's README describes the library.
    """

    @field_validator("title")
    @classmethod
    def _single_line(cls, title: str | None) -> str | None:
        """Refuse a title on several lines; drop invisible characters and collapse spaces.

        The same cleaning ``PATCH /libraries/{owner}/{repo}`` does, so what is declared is what
        is stored and a plan never shows the same title again.

        Args:
            title: The title as declared; ``None`` when left out.

        Returns:
            The cleaned title, or ``None``.

        Raises:
            ValueError: The title has a line break, or no visible text.
        """
        if title is None:
            return None
        if any(unicodedata.category(c) in {"Zl", "Zp"} or c in "\n\r\v\f\x85" for c in title):
            message = "the title must be a single line"
            raise ValueError(message)
        title = " ".join(_clean_text(title).split())
        if not title:
            message = "the title must have visible text"
            raise ValueError(message)
        return title

    @field_validator("description")
    @classmethod
    def _plain(cls, description: str | None) -> str | None:
        """Drop invisible characters and surrounding whitespace from the description.

        Args:
            description: The description as declared; ``None`` when left out.

        Returns:
            The cleaned description, or ``None``.
        """
        return None if description is None else _clean_text(description).strip()

    @field_validator("refs")
    @classmethod
    def _refs(cls, refs: list[str]) -> list[str]:
        """Check each ref and refuse one declared twice.

        Args:
            refs: The refs as declared.

        Returns:
            The refs, full SHAs lower-case.

        Raises:
            ValueError: A ref is malformed or declared twice.
        """
        checked = [_source_ref(r) for r in refs]
        if len(set(checked)) != len(checked):
            message = "a ref is declared twice"
            raise ValueError(message)
        return checked

    def library_id(self) -> str | None:
        """Return the canonical library ID: `id`, else the one derived from `url`.

        Returns:
            The lower-case ID, or None when `url` gives none (plan reports that entry).
        """
        if self.id is not None:
            return self.id.lower()
        try:
            return RepositoryUrl.parse(self.url).library_id.lower()
        except InvalidRepositoryUrlError:
            return None


class SourcesFile(Dto):
    """`exactdocs.sources.yaml`: the libraries an instance should have, for code review.

    It holds no credential: a private library is added in the UI with its credential first,
    then managed by the file.
    """

    version: Literal[1]
    """The file format's version: 1."""
    libraries: list[SourceLibrary] = Field(default_factory=list, max_length=MAX_SOURCES)
    """The declared libraries, each ID once."""

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        """Refuse two entries for one library ID (any letter case).

        Returns:
            The file.

        Raises:
            ValueError: An ID is declared twice.
        """
        seen: set[str] = set()
        for entry in self.libraries:
            library_id = entry.library_id()
            if library_id is None:
                continue
            if library_id in seen:
                message = f"library {library_id!r} is declared twice"
                raise ValueError(message)
            seen.add(library_id)
        return self


def sources_json_schema() -> dict[str, object]:
    """Return the JSON Schema of ``SourcesFile``: what is committed and served.

    Returns:
        The schema, with its dialect and title.
    """
    return {
        "$schema": SOURCES_SCHEMA_DIALECT,
        **SourcesFile.model_json_schema(),
        "title": SOURCES_SCHEMA_TITLE,
    }


class PlanSourcesCommand(Dto):
    """Compare a sources file with the instance; nothing is changed."""

    sources: SourcesFile
    """The file, as JSON (the server never parses YAML)."""
    prune: bool = Field(default=False)
    """Mark undeclared libraries and `manual` versions as removed by apply."""


class ApplySourcesCommand(PlanSourcesCommand):
    """Plan again, then apply the plan library by library; only `prune` removes anything."""
