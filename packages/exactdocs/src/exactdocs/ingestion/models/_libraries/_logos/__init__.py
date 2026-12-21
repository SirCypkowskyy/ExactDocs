"""A library's logo: where it may be, how each candidate is checked and the one it shows."""

from exactdocs.ingestion.models._libraries._logos._candidates import (
    check_logo,
    logo_candidates,
    pick_logo,
)
from exactdocs.ingestion.models._libraries._logos._records import FetchedFile, ProjectLogo
from exactdocs.ingestion.models._libraries._logos._sizes import image_size
from exactdocs.ingestion.models._libraries._logos._svg_cleaning import clean_svg

__all__ = [
    "FetchedFile",
    "ProjectLogo",
    "check_logo",
    "clean_svg",
    "image_size",
    "logo_candidates",
    "pick_logo",
]
