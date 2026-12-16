"""Where the checker reads sources and fixtures."""

from pathlib import Path
from typing import Final

PACKAGES: Final[Path] = Path(__file__).resolve().parents[5]
"""Root of the Python workspace."""
BUNDLED_WEB: Final[Path] = Path("exactdocs/src/exactdocs/_web")
"""Only the ignored bundle below packages, never a namesake in another domain."""
EXCLUDED_PARTS: Final[frozenset[str]] = frozenset({"migrations"})
"""Alembic revision conventions differ from those of the application."""
FIXTURES: Final[Path] = Path(__file__).resolve().parents[2] / "fixtures" / "conventions"
"""Sources used to pin convention diagnostics."""
FIXTURE_PATHS: Final[dict[str, str]] = {
    "constant_outside_constants.py": "constant_outside_constants.py",
    "constant_not_final.py": "pkg/constants.py",
    "constant_without_docstring.py": "pkg/constants/_limits.py",
    "function_without_docstring.py": "function_without_docstring.py",
    "docstring_missing_args.py": "docstring_missing_args.py",
    "docstring_missing_returns.py": "docstring_missing_returns.py",
    "field_without_docstring.py": "field_without_docstring.py",
    "model_without_attribute_docstrings.py": "model_without_attribute_docstrings.py",
    "dataclass_flags.py": "dataclass_flags.py",
    "marker_without_reason.py": "marker_without_reason.py",
    "good_module.py": "good_module.py",
    "good_constants.py": "pkg/constants/_limits.py",
    "good_kinds.py": "pkg/kinds.py",
    "bad_kinds.py": "pkg/kinds.py",
}
"""Fixture names and virtual paths in diagnostic order."""
