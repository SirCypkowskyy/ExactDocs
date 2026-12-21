"""The base every retrieval DTO builds on, and the text types several of them share."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, WithJsonSchema

from exactdocs.retrieval.constants._queries import MAX_TAG
from exactdocs.retrieval.models import RetrievalMode
from exactdocs_kernel import LIBRARY_ID_PATTERN, MAX_NAME


class Dto(BaseModel):
    """Base of every retrieval DTO: frozen, no unknown fields, field docstrings as descriptions."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


Tag = Annotated[str, StringConstraints(max_length=MAX_TAG)]


LibraryId = Annotated[str, StringConstraints(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)]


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


type RequestedSearchAllMode = Annotated[
    str,
    StringConstraints(max_length=MAX_NAME),
    WithJsonSchema(
        {
            "type": "string",
            "enum": [
                RetrievalMode.BM25.value,
                RetrievalMode.VECTOR.value,
                RetrievalMode.HYBRID.value,
            ],
            "maxLength": MAX_NAME,
            "description": "A retrieval mode that can search across libraries (see "
            "RetrievalMode), in any letter case and with or without spaces around it. The vector "
            "modes need an embedding model.",
        }
    ),
]
"""A mode named in a search across libraries: as ``RequestedMode``, but the schema lists only the
modes such a search can run. A mode that searches one version only is still text here, and the
use case answers it as unavailable, with the modes that can run."""
