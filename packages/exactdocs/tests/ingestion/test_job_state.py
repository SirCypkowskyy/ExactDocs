"""``JobState`` lives in ``kinds``, below ``errors``, and types a finished job's state (#916).

No stored step result holds a ``JobState`` (``jobs-13-types.txt``), so it keeps no older path.
"""

from pathlib import Path

import pytest

from exactdocs.ingestion.errors import JobFinishedError
from exactdocs.ingestion.kinds import JobState


def test_no_stored_step_result_names_the_state_of_a_job() -> None:
    stored = Path(__file__).with_name("jobs-13-types.txt").read_text().split()

    assert not [name for name in stored if name.endswith(".JobState")]


@pytest.mark.parametrize("state", [JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED])
def test_a_finished_job_names_the_state_it_ended_in(state: JobState) -> None:
    error = JobFinishedError("j1", state)

    assert error.job_state == state.value
    assert f"is {state.value}:" in str(error)
