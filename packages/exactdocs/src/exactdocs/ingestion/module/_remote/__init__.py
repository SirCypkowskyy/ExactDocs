"""The repository a library follows: the GitHub App, scheduled checks and its webhook."""

from exactdocs.ingestion.module._remote._assembly import Remote
from exactdocs.ingestion.module._remote._scheduling import Scheduling

__all__ = ["Remote", "Scheduling"]
