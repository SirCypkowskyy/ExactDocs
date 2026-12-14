"""The base every ingestion DTO builds on."""

from pydantic import BaseModel, ConfigDict


class Dto(BaseModel):
    """Base of every ingestion DTO: frozen, no unknown fields, field docstrings as descriptions."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)
