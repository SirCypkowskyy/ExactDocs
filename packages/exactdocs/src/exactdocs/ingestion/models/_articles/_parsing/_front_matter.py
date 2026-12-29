"""How an article's front matter is loaded, checked and read: its tags, title and description."""

import math
import sys
from collections.abc import Mapping
from typing import Any

import yaml

from exactdocs.ingestion.constants._models import (
    _FRONT_MATTER,
    _MAX_BASE_60,
    _MAX_RAW_TAGS,
    _NO_ALIASES,
)
from exactdocs.ingestion.models._articles._parsing._time_limit import check_time
from exactdocs_kernel import MAX_TAGS, normalize_tag


class NotJsonSafeError(ValueError):
    """Front matter holds values that cannot be stored as standard JSON."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "values must be text, numbers, booleans, null, lists or maps with text keys"
        )


class _FrontMatterLoader(yaml.SafeLoader):
    """Safe YAML loader without anchors and aliases and with dates kept as text.

    Aliases would let a few hundred bytes expand into gigabytes once the metadata is serialised
    (and make it recursive), so they are rejected while the document is composed.
    """

    def compose_node(self, parent: yaml.Node | None, index: object) -> yaml.Node | None:
        """Compose a node, refusing anchors and aliases.

        Args:
            parent: The node being composed around it, if any.
            index: Its key or position in ``parent``.

        Returns:
            The composed node.

        Raises:
            MarkedYAMLError: The document uses an anchor or an alias.
        """
        check_time()
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise yaml.MarkedYAMLError(problem=_NO_ALIASES, problem_mark=event.start_mark)
        return super().compose_node(parent, index)

    def construct_yaml_int(self, node: yaml.ScalarNode) -> int:
        """Read an integer, refusing one in base 60 longer than ``_MAX_BASE_60``.

        Args:
            node: The scalar.

        Returns:
            Its value.

        Raises:
            NotJsonSafeError: It is too long.
        """
        if ":" in node.value and len(node.value) > _MAX_BASE_60:
            raise NotJsonSafeError
        return super().construct_yaml_int(node)


_FrontMatterLoader.add_constructor("tag:yaml.org,2002:int", _FrontMatterLoader.construct_yaml_int)

_FrontMatterLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def malformed_front_matter_length(body: str) -> int:
    """Length of the broken front-matter block ``parse_article`` left at the start of ``body``.

    Args:
        body: An article's body.

    Returns:
        The block's length in characters; 0 when the body does not start with one.
    """
    match = _FRONT_MATTER.match(body)
    return match.end() if match else 0


def checked_tags(front_matter: Mapping[str, Any]) -> tuple[tuple[str, ...], list[str]]:
    """Return the tags a parsed front matter declares, and the notes on its title and tags.

    Args:
        front_matter: The loaded front matter.

    Returns:
        The normalized tags, and the notes.
    """
    problems: list[str] = []
    declared = front_matter.get("title")
    if declared is not None and not isinstance(declared, str):
        problems.append("front matter title must be text")
    tags, tag_problems = front_matter_tags(front_matter)
    return tags, [*problems, *tag_problems]


def front_matter_description(front_matter: Mapping[str, Any]) -> str | None:
    """Take the front-matter ``description`` if it is text.

    Args:
        front_matter: The loaded front matter.

    Returns:
        The description, or None.
    """
    description = front_matter.get("description")
    return description if isinstance(description, str) else None


def front_matter_tags(front_matter: Mapping[str, Any]) -> tuple[tuple[str, ...], list[str]]:
    """Return the normalized tags a front matter declares, and what was wrong with them.

    ``tags`` is a list or a comma-separated string; invalid items are dropped, at most
    ``MAX_TAGS`` kept. Pure, so the tags of a stored article can be derived again from its
    stored front matter (re-tagging without a fetch).

    Args:
        front_matter: The loaded or stored front matter.

    Returns:
        The tags, and the notes on what was ignored.
    """
    problems: list[str] = []
    tags = front_matter.get("tags")
    if isinstance(tags, str):
        tags = tags.split(",")
    if tags is not None and not isinstance(tags, list):
        problems.append("front matter tags must be a list or a string")
        tags = []
    tags = tags or []
    if not all(isinstance(tag, str) for tag in tags):
        problems.append("front matter tags must be text; other items were ignored")
    named = [tag for tag in tags if isinstance(tag, str) and tag.strip()]
    skipped = max(0, len(named) - _MAX_RAW_TAGS)  # not even normalized: bounded work
    normalized = [normalize_tag(tag) for tag in named[:_MAX_RAW_TAGS]]
    if (invalid := normalized.count(None) + skipped) or len(set(normalized)) > MAX_TAGS:
        problems.append(f"front matter tags: {invalid} invalid ignored, at most {MAX_TAGS} kept")
    return tuple(dict.fromkeys(t for t in normalized if t))[:MAX_TAGS], problems


def load_front_matter(text: str) -> object:
    """Load YAML front matter with ``_FrontMatterLoader``.

    Args:
        text: The YAML between the ``---`` lines.

    Returns:
        What it loads to.

    Raises:
        NotJsonSafeError: It holds a value standard JSON cannot.
    """
    loader = _FrontMatterLoader(text)
    try:
        loaded = loader.get_single_data()
    finally:
        loader.dispose()
    if not _is_json_safe(loaded):
        raise NotJsonSafeError
    return loaded


def _is_json_safe(value: object) -> bool:
    """Tell whether standard JSON can hold it (no bytes, sets, dates, NaN or huge integers).

    Args:
        value: A loaded YAML value.

    Returns:
        True when it can be stored as JSON.
    """
    match value:
        case None | bool() | str():
            return True
        case int():  # Python does not write a longer one as text
            return abs(value) < 10**sys.int_info.default_max_str_digits
        case float():
            return math.isfinite(value)
        case list():
            return all(_is_json_safe(item) for item in value)
        case dict():
            return all(isinstance(k, str) and _is_json_safe(v) for k, v in value.items())
        case _:
            return False


def front_matter_reason(error: Exception) -> str:
    """Say what is wrong and where, without echoing the file's content.

    Args:
        error: Why the front matter did not load.

    Returns:
        The reason, with the line for a YAML error.
    """
    if isinstance(error, yaml.MarkedYAMLError) and error.problem_mark:
        # +2: the front matter starts on line 2 (after the opening ---), marks are 0-based
        where = f"at line {error.problem_mark.line + 2}"
        return f"{_NO_ALIASES} {where}" if error.problem == _NO_ALIASES else f"invalid YAML {where}"
    return str(error) if isinstance(error, ValueError) else "invalid YAML"
