"""Failures reported by CLI operations and their process exit codes."""

from exactdocs.bootstrap.cli.library._errors.import_failed import ImportFailedError
from exactdocs.bootstrap.cli.library._errors.sources_failed import SourcesFailedError
from exactdocs.bootstrap.cli.library._errors.status import exit_code
from exactdocs.bootstrap.cli.library._errors.usage import UsageError

__all__ = ["ImportFailedError", "SourcesFailedError", "UsageError", "exit_code"]
