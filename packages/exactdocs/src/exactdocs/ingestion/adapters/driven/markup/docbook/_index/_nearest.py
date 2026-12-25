"""Names that several files of a version may define, found from one of them."""

from collections import ChainMap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath

from exactdocs.ingestion.constants._markup import _INDEXED_NAME, _MAX_FOLDERS, _MAX_INDEXED


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- filled file by file
class Nearest[T]:
    """What the files of a version define by name; the definition nearest to the reader counts.

    A file's own definition comes first, then those of the files in its folder or below it, then
    of the folder above, and so on: in a repository with a book per language, each book finds its
    own. Of several in one folder, the one added first counts, so files are added in a fixed order.
    """

    files: dict[str, Mapping[str, T]] = field(default_factory=dict)
    """What each file defines."""
    folders: dict[str, dict[str, T]] = field(default_factory=dict)
    """What the files in each folder and below it define (``.`` is the repository's root)."""
    merged: set[tuple[str, int]] = field(default_factory=set)
    """The folders each part was put in (a part is known by its ``id``, and kept by ``files``)."""
    room: int = _MAX_INDEXED
    """Characters that may still be added."""
    full: bool = False
    """Whether a file's names were left out for want of room; no file after it is added."""

    def add(self, path: str, parts: Sequence[Mapping[str, T]], text: int) -> None:
        """Add what a file defines, unless the index has no room for it.

        Args:
            path: The file.
            parts: What it defines, the part that counts first; two files may share a part.
            text: How many characters of text the values hold.
        """
        new = [
            (folder, part)
            for folder in self._folders(path)
            for part in parts
            if part and (folder, id(part)) not in self.merged
        ]
        cost = text + _INDEXED_NAME * sum(len(part) for _, part in new)
        self.full = self.full or cost > self.room
        if self.full:
            return
        self.room -= cost
        self.files[path] = ChainMap(*parts)  # ty: ignore[invalid-argument-type]
        for folder, part in new:
            self.merged.add((folder, id(part)))
            place = self.folders.setdefault(folder, {})
            for name, value in part.items():
                place.setdefault(name, value)

    def find(self, path: str, name: str) -> T | None:
        """Find what a name means in a file.

        Args:
            path: The file that uses it.
            name: The name.

        Returns:
            The nearest definition, or None when no file has one.
        """
        if (value := self.files.get(path, {}).get(name)) is not None:
            return value
        for folder in self._folders(path):
            if (value := self.folders.get(folder, {}).get(name)) is not None:
                return value
        return None

    @staticmethod
    @lru_cache(maxsize=8)
    def _folders(path: str) -> tuple[str, ...]:
        """List the folders a file is in, the nearest first.

        Args:
            path: The file.

        Returns:
            The folders, of a very deep path only the ``_MAX_FOLDERS`` nearest to the root.
        """
        return tuple(map(str, PurePosixPath(path).parents[-_MAX_FOLDERS:]))
