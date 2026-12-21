"""One library's entry of a sources file, as declared."""

from exactdocs.ingestion.dtos import SourceLibrary
from exactdocs.ingestion.errors import InvalidSourcesError
from exactdocs.ingestion.models import (
    AutoSync,
    DeclaredLibrary,
    PathSelection,
    RepositoryUrl,
    TagRule,
)
from exactdocs.ingestion.use_cases._libraries._chunking import chunking_of
from exactdocs_kernel import ValidationError


def declared_entry(index: int, entry: SourceLibrary) -> DeclaredLibrary:
    """Normalize one entry of a sources file the way the server stores its settings.

    Args:
        index: Its position in ``libraries``.
        entry: The entry.

    Returns:
        The declared library.

    Raises:
        InvalidSourcesError: A setting cannot be stored (the URL, a pattern, a tag, the chunking
            or the schedule).
    """
    named = entry.id or f"url of entry {index}"
    try:
        url = RepositoryUrl.parse(entry.url)
        library_id = (entry.id or url.library_id).lower()
        named = library_id
        selection = PathSelection.of(entry.include_paths or (), entry.exclude_paths or ())
        schedule = entry.auto_sync
        return DeclaredLibrary(
            library_id=library_id,
            url=url,
            refs=tuple(entry.refs),
            include=None if entry.include_paths is None else selection.include,
            exclude=None if entry.exclude_paths is None else selection.exclude,
            tag_rules=None
            if entry.tag_rules is None
            else TagRule.many([(r.pattern, r.tag) for r in entry.tag_rules]),
            chunking=chunking_of(entry.chunking),
            title=entry.title,
            description=entry.description,
            manages_auto_sync=schedule is not None,
            auto_sync=AutoSync(library=library_id, **schedule.model_dump()) if schedule else None,
        )
    except ValidationError as exc:
        raise InvalidSourcesError(index, named, str(exc)) from None
