"""What one reStructuredText conversion knows and collects."""

import posixpath
from dataclasses import dataclass, field

from exactdocs.ingestion.adapters.driven.markup._includes import repository_path
from exactdocs.ingestion.adapters.driven.markup._repeats import Repeats
from exactdocs.ingestion.models import IncludeRefused
from exactdocs.ingestion.ports.driven import IncludedFiles


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class Context(Repeats):
    """What one conversion knows and collects; directives and roles reach it through settings."""

    path: str
    """The article's repository path."""
    files: IncludedFiles
    """Reads the files ``include`` and ``literalinclude`` name."""
    root: str = ""
    """The source root: the folder of the nearest ``conf.py`` above the article ('' for the
    repository root)."""
    highlight: str = ""
    """The language of ``::`` blocks from ``conf.py`` (empty: none)."""
    parents: dict[str, str] = field(default_factory=dict)
    """The file that included each included file."""
    unknown_directives: dict[str, None] = field(default_factory=dict)
    """Unknown directive names, in order of appearance."""
    unknown_roles: dict[str, None] = field(default_factory=dict)
    """Unknown role names, in order of appearance."""
    fragments: int = 0
    """How deep the content of unknown directives is being parsed again."""

    @property
    def folder(self) -> str:
        """The article's folder ('' at the repository root)."""
        return posixpath.dirname(self.path)

    def resolve(self, target: str) -> str | None:
        """Resolve a path an article names, as Sphinx does: ``/x`` from the source root.

        Args:
            target: The path as written.

        Returns:
            The repository path, or None when it leaves the repository or is not a plain path.
        """
        return repository_path(target, folder=self.folder, root=self.root)

    def link(self, target: str) -> str:
        """Write a repository path as a link from the article (relative to its folder).

        Args:
            target: A repository path.

        Returns:
            The link target.
        """
        return posixpath.relpath(target, self.folder or ".")

    def chain(self, source: str) -> list[str]:
        """The files that led to ``source``: it, the file that included it, ... the article.

        Args:
            source: A file being read.

        Returns:
            The chain, ``source`` first.
        """
        chain = [source]
        while (parent := self.parents.get(chain[-1])) is not None and parent not in chain:
            chain.append(parent)
        return chain

    def read(self, target: str, what: str) -> str | None:
        """Read a file an include names; a refusal becomes a note.

        Args:
            target: Its repository path.
            what: The directive, for the note.

        Returns:
            The text, or None when it could not be read.
        """
        result = self.files.read(target)
        if isinstance(result, IncludeRefused):
            self.notes.append(f"{what} {target}: {result.reason}")
            return None
        return result
