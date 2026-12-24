"""What liveness answers to a caller whose ``Host`` is not trusted."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Alive(BaseModel):
    """Liveness payload for a caller whose ``Host`` is not trusted: nothing but that it is up."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    status: Literal["ok"]
    """Always `ok`: an answer at all means the process is up."""
