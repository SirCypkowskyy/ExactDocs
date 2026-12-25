"""Keep a table that grows far beyond its source as text, before docutils builds its cells."""

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._tables._csv import CsvTable
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._tables._drawn import (
    limit_drawn_tables,
)

__all__ = ["CsvTable", "limit_drawn_tables"]
