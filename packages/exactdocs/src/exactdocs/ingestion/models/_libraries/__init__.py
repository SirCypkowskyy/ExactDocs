"""A library as a whole.

What it is created from, where its articles come from, how the instance lists it, the person
who asks for something and the role an action on it needs.
"""

from exactdocs.ingestion.models._libraries._records import (
    Access,
    ImportSource,
    KnownLibrary,
    NewLibrary,
    Person,
)

__all__ = [
    "Access",
    "ImportSource",
    "KnownLibrary",
    "NewLibrary",
    "Person",
]
