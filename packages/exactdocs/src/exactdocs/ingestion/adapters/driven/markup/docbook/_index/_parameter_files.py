"""Reads what the DOCTYPEs of a version declare, in themselves and in the files they name."""

import posixpath
from collections import ChainMap, deque
from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.ingestion.adapters.driven.markup._includes import include_path
from exactdocs.ingestion.adapters.driven.markup.docbook._index._declarations import Declarations
from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile
from exactdocs.ingestion.adapters.driven.markup.docbook._index._scan import (
    declarations,
    doctype,
    unprotected,
)
from exactdocs.ingestion.constants._markup import (
    _COMMENT,
    _DOCTYPE_ROOT,
    _ROOTS,
)
from exactdocs.ingestion.constants._restructuredtext import _MAX_PARAMETER_REFERENCES
from exactdocs.ingestion.models import IncludeRefused, check_time
from exactdocs.ingestion.ports import IncludedFiles


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- counts what it reads
class ParameterFiles:
    """Reads DOCTYPEs and the parameter entity files they name, each file once for a version."""

    files: IncludedFiles
    """Reads the files, within the limits of one article's includes for the whole version."""
    known: dict[str, Declarations | IncludeRefused] = field(default_factory=dict)
    """What each file read declares, or why it was not read, by path."""
    room: int = _MAX_PARAMETER_REFERENCES
    """How many more references may be followed in this version."""

    def declared(
        self, path: str, source: str
    ) -> tuple[str, list[Mapping[str, str | EntityFile]], list[str]]:
        """Read what a DocBook file's DOCTYPE declares, then the files it refers to.

        Args:
            path: The DocBook file's path.
            source: Its text.

        Returns:
            The root element the DOCTYPE names (empty without a DocBook one); the entities of each
            text read, the DOCTYPE's own first (the first of a name counts); and which files were
            not read and why, in words for users. A DOCTYPE that never closes raises
            ``doctype``'s error.
        """
        found = doctype(source)
        root = _DOCTYPE_ROOT.match(found[2]) if found else None
        if found is None or root is None or root[1].lower() not in _ROOTS:
            return "", [], []
        parts: list[Mapping[str, str | EntityFile]] = []
        refused: list[str] = []
        parameters: ChainMap[str, EntityFile | None] = ChainMap()
        seen = {path}
        followed: set[str] = set()
        queue: deque[tuple[Declarations, tuple[str, ...]]] = deque(
            [(declarations(found[2], posixpath.dirname(path)), (path,))]
        )
        while queue:
            declared, chain = queue.popleft()
            parts.append(declared.entities)
            parameters.maps.append(declared.parameters)  # ty: ignore[invalid-argument-type]
            for name in declared.references:
                check_time()
                file = parameters.get(name)
                if file is None or name in followed or self.room <= 0:
                    continue
                self.room -= 1
                followed.add(name)
                checked = include_path(file.path, chain)
                read = checked if isinstance(checked, IncludeRefused) else self._read(checked)
                if isinstance(read, IncludeRefused):
                    refused.append(f"entities of {file.named} not read: {read.reason}")
                elif checked not in seen:
                    seen.add(str(checked))
                    queue.append((read, (*chain, str(checked))))
        return root[1].lower(), parts, refused

    def _read(self, path: str) -> Declarations | IncludeRefused:
        """Read a file of declarations, once however many DOCTYPEs name it.

        Args:
            path: Its repository path.

        Returns:
            What it declares, or why it is not read.
        """
        if path not in self.known:
            text = self.files.read(path)
            self.known[path] = (
                text
                if isinstance(text, IncludeRefused)
                else declarations(unprotected(text, "", (_COMMENT,)), posixpath.dirname(path))
            )
        return self.known[path]
