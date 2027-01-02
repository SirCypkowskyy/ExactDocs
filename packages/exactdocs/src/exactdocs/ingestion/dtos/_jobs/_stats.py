"""Job statistics per day, and the libraries in a given sync state."""

from collections.abc import Sequence
from datetime import date
from typing import Literal, Self

from pydantic import ConfigDict, Field

from exactdocs.ingestion.constants._jobs import MAX_STATS_DAYS
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.kinds import JOB_KINDS, JobState, SyncState
from exactdocs.ingestion.models import JobDayCount


class JobStatsQuery(Dto):
    """Which UTC days the job statistics cover, both included; at most ``MAX_STATS_DAYS``."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    bucket: Literal["day"] = "day"
    """How jobs are grouped: `day` (UTC days) is the only bucket."""
    start: date | None = Field(
        default=None,
        alias="from",
        description=(
            "The first UTC day counted (`YYYY-MM-DD`); default: 29 days before `to`. At most "
            f"{MAX_STATS_DAYS} days are counted at once."
        ),
    )
    """The first day counted, sent as `from`; its schema description names ``MAX_STATS_DAYS``."""
    end: date | None = Field(
        default=None,
        alias="to",
        description="The last UTC day counted (`YYYY-MM-DD`), included; default: today (UTC).",
    )
    """The last day counted, sent as `to`."""


class JobDayStats(Dto):
    """The jobs queued on one UTC day, counted by the state they are in now and by kind."""

    day: date
    """The UTC day the jobs were queued on."""
    total: int
    """How many jobs were queued that day."""
    by_state: dict[JobState, int]
    """How many of them are in each state now; every state is listed, 0 included."""
    by_kind: dict[str, int]
    """How many of them are of each kind; every kind is listed, 0 included."""


class JobStats(Dto):
    """Jobs per UTC day, every day of the range listed (a day without jobs counts 0)."""

    bucket: Literal["day"]
    """How the jobs are grouped: `day`."""
    start: date = Field(serialization_alias="from")
    """The first day counted, as `from`."""
    end: date = Field(serialization_alias="to")
    """The last day counted, included, as `to`."""
    days: list[JobDayStats]
    """One entry per day from `from` to `to`, oldest first."""

    @classmethod
    def of(cls, counts: Sequence[JobDayCount], *, start: date, end: date) -> Self:
        """Spread the counts over every day of the range, zero-filling the days without jobs.

        Args:
            counts: The counts per (day, state, kind) that have jobs.
            start: The first day.
            end: The last day, included.

        Returns:
            The statistics, one entry per day.
        """
        kinds = list(JOB_KINDS) + sorted({c.kind for c in counts} - set(JOB_KINDS))
        days: dict[date, tuple[dict[JobState, int], dict[str, int]]] = {}
        day = start
        while day <= end:
            days[day] = (dict.fromkeys(JobState, 0), dict.fromkeys(kinds, 0))
            day = date.fromordinal(day.toordinal() + 1)
        for count in counts:
            if count.day in days:
                by_state, by_kind = days[count.day]
                by_state[count.state] += count.count
                by_kind[count.kind] += count.count
        return cls(
            bucket="day",
            start=start,
            end=end,
            days=[
                JobDayStats(
                    day=day,
                    total=sum(by_state.values()),
                    by_state=by_state,
                    by_kind=by_kind,
                )
                for day, (by_state, by_kind) in days.items()
            ],
        )


class SyncStatesQuery(Dto):
    """Which libraries to find by the state of their latest sync."""

    states: list[SyncState] = Field(min_length=1)
    """The states the library may be in: its newest `import` or `refresh` job's, or no access."""


class LibrariesInSyncStates(Dto):
    """The libraries the caller may read whose latest sync is in one of the states asked for."""

    libraries: list[str]
    """Their IDs, case-folded and sorted; a library that never synced is in none."""
