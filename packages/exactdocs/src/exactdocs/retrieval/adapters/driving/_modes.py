"""The retrieval mode as a request names it."""

from typing import Annotated

from pydantic import StringConstraints, WithJsonSchema

from exactdocs.retrieval.models import RetrievalMode
from exactdocs_kernel import MAX_NAME

type RequestedMode = Annotated[
    str,
    StringConstraints(max_length=MAX_NAME),
    WithJsonSchema(
        {
            "type": "string",
            "enum": [mode.value for mode in RetrievalMode],
            "maxLength": MAX_NAME,
            "description": "A retrieval mode (see RetrievalMode), in any letter case and with or "
            "without spaces around it.",
        }
    ),
]
"""A mode named in a request. The schema lists every mode, and the value stays the text that was
sent: only the use case knows which modes can run, reads the name in any letter case and answers
an unknown one with that list."""
