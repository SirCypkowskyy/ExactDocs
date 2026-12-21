"""A repository's context7.json: fetching it, and what it prefills."""

import logging

from exactdocs.ingestion.constants import CONTEXT7_FILE, CONTEXT7_MAX_BYTES
from exactdocs.ingestion.dtos import Context7Out
from exactdocs.ingestion.errors import InvalidContext7Error, PreviewBusyError
from exactdocs.ingestion.models import (
    Credential,
    FetchedFile,
    PathSelection,
    RepositoryUrl,
    ResolvedRef,
    parse_context7,
)
from exactdocs.ingestion.ports.driven import RepositoryTree
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._repositories._refs import full_refs
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


def prefilled(selection: PathSelection, context7: Context7Read) -> PathSelection:
    """Keep the paths a user sent; without any, take those of ``context7.json`` (LIB-06).

    Args:
        selection: The paths the user sent.
        context7: What reading ``context7.json`` gave.

    Returns:
        The selection to apply.
    """
    if selection.include or selection.exclude or context7.config is None:
        return selection
    return context7.config.selection or selection


def context7_out(context7: Context7Read) -> Context7Out | None:
    """Map a usable ``context7.json`` to the boundary.

    Args:
        context7: What reading it gave.

    Returns:
        The file's settings, or None when there is none or it is ignored.
    """
    return None if context7.config is None else Context7Out.from_model(context7.config)


async def fetch_context7(
    tree: RepositoryTree | None,
    repository: RepositoryUrl,
    resolved: ResolvedRef,
    credential: Credential | None,
    *,
    busy_raises: bool = False,
) -> Context7Read:
    """Read only the root ``context7.json`` of the pinned commit; raises only when told to.

    The file is a pre-fill: whatever goes wrong (the remote, every preview slot busy for longer
    than a preview waits, the disk) is a warning and adding or previewing goes on without it,
    except that ``busy_raises`` lets ``PreviewBusyError`` through. Without a tree (a module
    built with no git) there is no file.

    Args:
        tree: Reads the file; None: there is none.
        repository: The repository.
        resolved: The pinned ref.
        credential: The library's credential, if any.
        busy_raises: Let ``PreviewBusyError`` through instead of a warning.

    Returns:
        The parsed file, or why it is ignored.

    Raises:
        PreviewBusyError: No preview slot was free in time, with ``busy_raises``.
    """
    if tree is None:
        return Context7Read()
    try:
        found = await tree.read_file(
            repository,
            resolved.commit_sha,
            CONTEXT7_FILE,
            max_bytes=CONTEXT7_MAX_BYTES,
            refs=full_refs(resolved.kind, resolved.name),
            credential=credential,
        )
    except PreviewBusyError:
        if busy_raises:
            raise
        reason = "it was not read, every preview slot is busy; try again shortly"
    except DomainError as error:
        log.warning("could not fetch context7.json: %s", type(error).__name__)
        reason = f"it could not be fetched: {error}"
    except Exception:
        log.exception("could not read context7.json")
        reason = "it could not be read"
    else:
        return _context7_of(found)
    return Context7Read(warning=str(InvalidContext7Error(reason)))


def _context7_of(found: FetchedFile) -> Context7Read:
    """Parse a fetched ``context7.json``.

    Args:
        found: What the tree read.

    Returns:
        The parsed file, or why it is ignored; nothing when the commit has none.
    """
    if found.problem is not None:
        return Context7Read(warning=str(InvalidContext7Error(found.problem)))
    if found.data is None:
        return Context7Read()
    try:
        return Context7Read(config=parse_context7(found.data))
    except InvalidContext7Error as error:
        return Context7Read(warning=str(error))
