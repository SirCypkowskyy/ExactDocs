"""Arguments that several of the search tools take."""

from typing import Annotated

from pydantic import Field

from exactdocs_kernel import CLAMPED, LIBRARY_ARGUMENT, MAX_NAME

LibraryArgument = Annotated[
    str, Field(min_length=1, max_length=MAX_NAME, description=LIBRARY_ARGUMENT)
]
"""A tool's ``library``: an ID, or a name the server resolves before the call (#573)."""
SearchLimit = Annotated[
    int, Field(ge=1, le=50, description=f"How many results, best first: 1 to 50; {CLAMPED}")
]
"""A search's ``limit``."""
PathPrefix = Annotated[
    str,
    Field(
        max_length=MAX_NAME,
        description="Directory, as list_articles takes it: 'guide' keeps guide/..; empty: all",
    ),
]
"""A search's ``path_prefix`` (#573), read as ``list_articles`` reads it."""
