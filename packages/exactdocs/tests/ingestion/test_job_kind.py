"""Job kinds and git transports are closed sets: a stored job still reads, an unknown value is
refused, and JSON carries the plain value."""

import pickle  # ruff: ignore[suspicious-pickle-import]  # fixed, trusted fixtures

import pytest

from exactdocs.ingestion.dtos import EnqueueJobCommand, JobSummary
from exactdocs.ingestion.errors import UnknownJobKindError
from exactdocs.ingestion.kinds import IMPORT_KINDS, JOB_KINDS, GitTransport, JobKind
from exactdocs.ingestion.models import Job, ProposedId, RepositoryHost, RepositoryUrl

OLD_IMPORT_JOB = (
    b"\x80\x05\x95\x17\x01\x00\x00\x00\x00\x00\x00\x8c\x1aexactdocs.ingestion.models\x94"
    b"\x8c\x03Job\x94\x93\x94)\x81\x94]\x94(\x8c\x02j1\x94\x8c\x06import\x94\x8c\x0e/acme/paym"
    b"ents\x94\x8c\x031.4\x94\x8c\x19exactdocs.ingestion.kinds\x8c\x08"
    b"JobState\x94\x93\x94\x8c\x06queued\x94\x85\x94R\x94NNK\x00K\x00)K\x00K\x00K\x00K\x00K"
    b"\x00NNh\x00\x8c\rVersionOrigin\x94\x93\x94\x8c\x06manual\x94\x85\x94R\x94N\x8c\x08d"
    b"atetime\x94\x8c\x08datetime\x94\x93\x94C\n\x07\xea\x0c\x01\x00\x00\x00\x00\x00\x00\x94h\x13\x8c\x08ti"
    b"mezone\x94\x93\x94h\x13\x8c\ttimedelta\x94\x93\x94K\x00K\x00K\x00\x87\x94R\x94\x85\x94R\x94\x86"
    b"\x94R\x94NNNNeb."
)
"""A queued ``import`` job pickled before ``JobKind`` was an enum: its kind is plain text.

Its state names ``JobState`` in ``kinds``, where #916 moved it; no stored list holds that type.
"""


def test_a_job_pickled_before_the_enum_still_finds_its_handler() -> None:
    job = pickle.loads(OLD_IMPORT_JOB)  # ruff: ignore[suspicious-pickle-usage]  # literal above

    assert isinstance(job, Job)
    assert job.kind == JobKind.IMPORT
    assert job.kind in IMPORT_KINDS
    assert {JobKind.IMPORT: "handler"}.get(job.kind) == "handler"


def test_the_kinds_keep_their_values_and_order() -> None:
    assert tuple(JobKind) == JOB_KINDS
    assert [kind.value for kind in JOB_KINDS] == [
        "import",
        "refresh",
        "reprocess",
        "retag",
        "rechunk",
        "collect",
        "embed",
        "push",
    ]


def test_a_kind_outside_the_set_is_refused() -> None:
    with pytest.raises(ValueError, match="sync"):
        JobKind("sync")


async def test_enqueueing_an_unknown_kind_is_an_unknown_job_kind(build_module) -> None:
    with pytest.raises(UnknownJobKindError, match="'sync'"):
        await build_module().enqueue_job(
            EnqueueJobCommand(kind="sync", library="/acme/payments", version="1.4")
        )


def test_a_job_summary_carries_the_plain_kind() -> None:
    job = pickle.loads(OLD_IMPORT_JOB)  # ruff: ignore[suspicious-pickle-usage]  # literal above

    dumped = JobSummary.from_model(job).model_dump(mode="json", include={"kind"})

    assert dumped == {"kind": "import"}


@pytest.mark.parametrize(
    ("url", "transport"),
    [
        ("https://github.com/acme/payments.git", GitTransport.HTTPS),
        ("HTTP://localhost/acme/payments.git", GitTransport.HTTP),
        ("ssh://git@github.com/acme/payments.git", GitTransport.SSH),
        ("git@github.com:acme/payments.git", GitTransport.SSH),
        ("file:///srv/git/payments", GitTransport.FILE),
    ],
)
def test_a_repository_url_names_its_transport(url: str, transport: GitTransport) -> None:
    repository = RepositoryUrl.parse(url)

    assert repository.transport is transport
    assert repository.credential_scope.startswith(f"{transport.value}://")


def test_a_scheme_parse_refuses_keeps_its_own_credential_scope() -> None:
    url = "git://example.com:9418/acme/payments.git"  # only a test builds one without ``parse``
    repository = RepositoryUrl(url=url, host_kind=RepositoryHost.GIT, library_id=ProposedId("/x/y"))

    assert repository.transport is None
    assert repository.credential_scope == "git://example.com:9418"
