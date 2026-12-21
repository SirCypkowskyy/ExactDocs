"""What an import keeps of an article and its tags, and what copying a version takes along."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from exactdocs.ingestion.kinds import RefKind
from exactdocs.ingestion.models._articles._parsing._article import (
    ParsedArticle,
    stored_front_matter_problems,
)
from exactdocs.ingestion.models._articles._parsing._front_matter import (
    checked_tags,
    front_matter_description,
    front_matter_tags,
)
from exactdocs.ingestion.models._articles._parsing._images import image_paths
from exactdocs.ingestion.models._articles._tags import ImportedTags, TagRule, imported_tags

type ArticleTags = Mapping[str, tuple[str, ...]]
"""Article path -> every tag the article carries now."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TaggedPath:
    """Manual tags the catalog stored for a path, and the manifests whose articles they touched."""

    library: str
    """The library ID."""
    path: str
    """The article's repository path."""
    tags: tuple[str, ...]
    """Its manual tags, normalized."""
    retagged: Mapping[str, ArticleTags]
    """Manifest ID -> its touched articles."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredArticleTags:
    """What a stored article's imported tags are derived from, and what they are now."""

    path: str
    """The article's repository path."""
    front_matter: Mapping[str, Any]
    """Its stored front matter."""
    tags: tuple[str, ...]
    """Imported: path rules and front matter (manual tags are kept apart)."""

    def retagged(self, rules: Sequence[TagRule]) -> ImportedTags:
        """Return the imported tags the article gets under ``rules`` (as an import would).

        Args:
            rules: The library's tag rules.

        Returns:
            The imported tags and their sources.
        """
        return imported_tags(self.path, front_matter_tags(self.front_matter)[0], rules)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredArticle:
    """What an import stored for a file: an import of the same file takes it instead of parsing.

    Found by path, git blob SHA and ``PARSER_VERSION``: the title and the image links depend on
    the path, everything else on the bytes and the parser. Tags are not stored here: they are
    derived again (path rules are the library's settings, which may have changed).
    """

    path: str
    """The file's repository path."""
    blob_sha: str
    """The file's git blob SHA."""
    title: str
    """The title the parse gave."""
    front_matter: Mapping[str, Any]
    """The front matter the parse gave."""
    content: str
    """The body the parse gave."""

    def parsed(self) -> ParsedArticle | None:
        """Return what ``parse_article`` gives the file, rebuilt without parsing it.

        ``None`` when only a parse can tell whether the front matter was malformed (kept in the
        body, with a note to list again; ``stored_front_matter_problems``).

        Returns:
            The parsed article, or ``None``.
        """
        kept = stored_front_matter_problems(
            self.path, self.content, self.front_matter, self.blob_sha
        )
        if kept is None:
            return None
        front_matter = dict(self.front_matter)
        tags, problems = checked_tags(front_matter)
        return ParsedArticle(
            path=self.path,
            title=self.title,
            body=self.content,
            tags=tags,
            description=front_matter_description(front_matter),
            front_matter=front_matter,
            problems=(*kept, *problems),
            images=image_paths(self.path, self.content),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredTags:
    """The active manifest of a version, with the tag sources of its articles."""

    manifest_id: str
    """The active manifest."""
    articles: tuple[StoredArticleTags, ...]
    """Every article's tag sources."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CopiedArticle:
    """An article of a version's copied manifest, with its stored text (re-chunking)."""

    path: str
    """The file's repository path."""
    blob_sha: str
    """The file's git blob SHA."""
    title: str
    """The stored title."""
    front_matter: Mapping[str, Any]
    """The stored front matter."""
    tags: tuple[str, ...]
    """Imported: path rules and front matter (manual tags are kept apart)."""
    content: str
    """The stored body."""

    def parsed(self) -> ParsedArticle | None:
        """Return the article as the parser gave it: what a chunker cuts.

        ``None`` when only a parse of the file can tell whether its front matter was malformed
        (``stored_front_matter_problems``): the version is then re-imported.

        Returns:
            The parsed article, or ``None``.
        """
        problems = stored_front_matter_problems(
            self.path, self.content, self.front_matter, self.blob_sha
        )
        if problems is None:
            return None
        return ParsedArticle(
            path=self.path,
            title=self.title,
            body=self.content,
            front_matter=dict(self.front_matter),
            problems=problems,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CopiedVersion:
    """A version's active manifest copied into a new pending one, to be re-chunked."""

    manifest_id: str
    """The copy: pending, with the same entries, images and renames."""
    kind: RefKind
    """What the version's ref is."""
    commit_sha: str
    """The commit the version serves."""
    articles: tuple[CopiedArticle, ...]
    """Every article, with its stored text."""
