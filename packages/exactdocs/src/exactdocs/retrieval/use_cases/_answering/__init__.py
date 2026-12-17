"""What the answering agent reads: one version, or every library in a question's scope."""

from exactdocs.retrieval.use_cases._answering._libraries_scope import LibrariesScope
from exactdocs.retrieval.use_cases._answering._version_browser import VersionBrowser

__all__ = ["LibrariesScope", "VersionBrowser"]
