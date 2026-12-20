"""The base every retrieval DTO builds on, and the text types several of them share."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from exactdocs.retrieval.constants import MAX_TAG
from exactdocs_kernel import LIBRARY_ID_PATTERN, MAX_NAME


class Dto(BaseModel):
    """Base of every retrieval DTO: frozen, no unknown fields, field docstrings as descriptions."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


Tag = Annotated[str, StringConstraints(max_length=MAX_TAG)]


LibraryId = Annotated[str, StringConstraints(pattern=LIBRARY_ID_PATTERN, max_length=MAX_NAME)]
