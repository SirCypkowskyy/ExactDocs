"""Read a bounded YAML sources file into a JSON-safe request."""

import json
from typing import Any

import yaml

from exactdocs.bootstrap.cli.client import printable
from exactdocs.bootstrap.cli.constants import MAX_SOURCES_BYTES
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._files import read_capped
from exactdocs.bootstrap.cli.library._sources.anchor import AnchorRefusedError
from exactdocs.bootstrap.cli.library._sources.loader import NoAliasLoader


def _load_yaml(text: str) -> object:
    """Load one YAML document with ``NoAliasLoader``.

    Args:
        text: The document.

    Returns:
        Its content.
    """
    loader = NoAliasLoader(text)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def read_sources(path: str) -> dict[str, Any]:
    """Load a sources file as YAML (safe, no anchors or aliases), capped; the server gets JSON.

    Args:
        path: The file.

    Returns:
        The file's content, JSON-safe (a YAML date becomes its text and the server refuses it).

    Raises:
        UsageError: It cannot be read, is too large, is not YAML, uses an anchor or alias,
            or is not a mapping.
    """
    try:
        data = read_capped(path, MAX_SOURCES_BYTES, secret=False)
        text = data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        message = f"cannot read {printable(path)} ({exc.__class__.__name__})"
        raise UsageError(message) from None
    if len(data) > MAX_SOURCES_BYTES:
        message = f"{printable(path)} is over {MAX_SOURCES_BYTES // 1024} KB"
        raise UsageError(message)
    try:
        loaded = _load_yaml(text)
    except AnchorRefusedError as exc:
        where = exc.problem_mark
        line = f" at line {where.line + 1}" if where is not None else ""
        message = (
            f"{printable(path)} uses a YAML anchor or alias{line}; "
            "a sources file cannot use them, write each value out"
        )
        raise UsageError(message) from None
    except yaml.YAMLError as exc:
        where = getattr(exc, "problem_mark", None)
        line = f" at line {where.line + 1}" if where is not None else ""
        message = f"{printable(path)} is not valid YAML{line}"
        raise UsageError(message) from None
    if not isinstance(loaded, dict):
        message = f"{printable(path)} is not a sources file: expected `version` and `libraries`"
        raise UsageError(message)
    return json.loads(json.dumps(loaded, default=str))
