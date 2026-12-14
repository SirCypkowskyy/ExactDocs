"""The base every ingestion DTO builds on."""

from pydantic import BaseModel, ConfigDict


class Dto(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)
