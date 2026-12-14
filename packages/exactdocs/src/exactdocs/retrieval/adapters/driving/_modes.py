"""The retrieval mode as a request names it: any letter case, with or without padding."""

from typing import Annotated

from pydantic import BeforeValidator, WithJsonSchema

from exactdocs.retrieval.models import RetrievalMode


def _known_mode(value: object) -> object:
    """Turn a mode's name into the mode, whatever its letter case and padding.

    Args:
        value: The field as the request sent it.

    Returns:
        The mode when the text names one. Anything else is returned unchanged, so the use case
        refuses an unknown name with the modes this instance can run now.
    """
    if not isinstance(value, str):
        return value
    try:
        return RetrievalMode(value.strip().casefold())
    except ValueError:
        return value


type RequestedMode = Annotated[
    RetrievalMode | str,
    BeforeValidator(_known_mode),
    WithJsonSchema({"type": "string", "enum": [mode.value for mode in RetrievalMode]}),
]
"""A mode named in a request. The schema lists every mode; an unknown name stays text, because
only the use case knows which modes can run and answers with that list."""
