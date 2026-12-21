"""A library as a whole.

What it is created from, where its articles come from, how the instance lists it, the person
who asks for something and the role an action on it needs; what an edit of its settings asks
of its versions, what a sources file declares for it and how that is applied, and its logo.
"""

from exactdocs.ingestion.models._libraries._logos import (
    FetchedFile,
    ProjectLogo,
    check_logo,
    clean_svg,
    image_size,
    logo_candidates,
    pick_logo,
)
from exactdocs.ingestion.models._libraries._records import (
    Access,
    ImportSource,
    KnownLibrary,
    NewLibrary,
    Person,
)
from exactdocs.ingestion.models._libraries._settings import SettingsChange
from exactdocs.ingestion.models._libraries._sources_file import (
    CurrentLibrary,
    DeclaredLibrary,
    LibraryUpdate,
    SourceError,
    SourcesField,
    SourcesPlan,
)
from exactdocs.ingestion.models._libraries._sources_plan import plan_sources

__all__ = [
    "Access",
    "CurrentLibrary",
    "DeclaredLibrary",
    "FetchedFile",
    "ImportSource",
    "KnownLibrary",
    "LibraryUpdate",
    "NewLibrary",
    "Person",
    "ProjectLogo",
    "SettingsChange",
    "SourceError",
    "SourcesField",
    "SourcesPlan",
    "check_logo",
    "clean_svg",
    "image_size",
    "logo_candidates",
    "pick_logo",
    "plan_sources",
]
