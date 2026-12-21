"""The ``[usage]`` section: daily usage counts and leaderboards."""

from pydantic import BaseModel, ConfigDict, Field

from exactdocs.usage.constants import DEFAULT_RETENTION_MONTHS, MAX_RETENTION_MONTHS


class UsageSettings(BaseModel):
    """The ``usage`` section: daily usage counts and leaderboards (``EXACTDOCS_USAGE__...``)."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    people_leaderboard: bool = False
    """Turn the people leaderboard on: people who opted in (`leaderboard_opt_in`) are ranked by
    name, and operators' usage reports name them. Off, nobody is named to anyone else. The
    libraries leaderboard is always on."""
    retention_months: int = Field(default=DEFAULT_RETENTION_MONTHS, ge=1, le=MAX_RETENTION_MONTHS)
    """How many months of daily counts are kept; older days are deleted every night."""
