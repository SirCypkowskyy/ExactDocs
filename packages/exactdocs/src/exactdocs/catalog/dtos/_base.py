"""The DTO bases and the paging and sync-state types shared by the catalog's DTOs."""

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from exactdocs_kernel import (
    MAX_LIMIT,
    MAX_OFFSET,
)


class Dto(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


class FromModel(BaseModel):
    """Boundary copy of a domain value object with the same field names."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", from_attributes=True, use_attribute_docstrings=True
    )


Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT)]
SyncState = Literal["queued", "running", "succeeded", "failed", "cancelled"]
"""The state of a library's latest sync: its newest import job's (ingestion's ``JobState``)."""
Offset = Annotated[int, Field(ge=0, le=MAX_OFFSET)]
