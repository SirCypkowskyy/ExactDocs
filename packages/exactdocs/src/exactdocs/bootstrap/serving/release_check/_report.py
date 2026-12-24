"""What the operators' routes answer about the release check."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReleaseCheckOut(BaseModel):
    """The release check: whether it is on, and the release it knows of."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    enabled: bool
    """Whether the server asks PyPI for the latest release (at most once a day)."""
    configured: bool
    """`update_check` is set in the configuration, which the web UI cannot change."""
    running: str
    """The ExactDocs version serving."""
    latest: str | None
    """The latest stable release the check found; null while it is off or has not found one."""
    update_available: bool
    """`latest` is newer than the running version (never for a development build)."""
    release_notes: str | None
    """The release notes of `latest`, when it is newer."""
    checked_at: datetime | None
    """When the check last asked, answered or not."""
