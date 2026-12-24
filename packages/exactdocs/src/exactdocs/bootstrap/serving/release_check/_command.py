"""The body that switches the release check."""

from pydantic import BaseModel, ConfigDict


class ReleaseCheckIn(BaseModel):
    """Switch the release check on or off."""

    model_config = ConfigDict(use_attribute_docstrings=True, extra="forbid")

    enabled: bool
    """On: the server asks PyPI for the latest release, at most once a day."""
