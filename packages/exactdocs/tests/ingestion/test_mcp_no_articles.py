"""#754: an agent sees why an import found no articles, and replaces the paths of a library that
has no imported version over MCP."""

from datetime import UTC, datetime
from typing import Never

import pytest

from exactdocs.ingestion.adapters.driving.mcp import (
    KnownLibrary,
    _Adder,
    _no_articles,
    _paths,
    _status,
)
from exactdocs.ingestion.constants import (
    ARTICLE_SUFFIXES,
    MAX_ANSWER_ERROR,
    MAX_ANSWER_PATHS,
    READ_SUFFIXES,
)
from exactdocs.ingestion.dtos import (
    AddedVersion,
    AddLibraryCommand,
    AddVersionCommand,
    ChunkingIn,
    JobList,
    JobSummary,
    ListLibraryJobsQuery,
    RetriedImport,
    RetryWithPathsCommand,
    SyncLibraryCommand,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.errors import NoArticlesError, UnknownRefError
from exactdocs.ingestion.models import JobState
from exactdocs_kernel import ValidationError

LIBRARY = "/keycloak/keycloak"


def _job(*, error: str | None = None, code: str | None = None, version: str = "main") -> JobSummary:
    return JobSummary.model_construct(
        id="job-1",
        kind="import",
        library=LIBRARY,
        version=version,
        commit_sha=None,
        state=JobState.FAILED,
        done=0,
        total=0,
        problems=[],
        chunked=0,
        reused=0,
        error=error,
        error_code=code,
        created_at=datetime.now(UTC),
        started_at=None,
        finished_at=None,
    )


def test_a_failed_job_names_its_message_on_its_line() -> None:
    line = _status(_job(error=str(NoArticlesError()), code=NoArticlesError.code))
    assert line == f"failed: {LIBRARY}@main, files 0/0, no_articles: {NoArticlesError()}"


def test_a_long_or_multi_line_message_stays_one_short_line() -> None:
    line = _status(_job(error="first\nsecond " + "x" * 1000, code="unexpected"), with_id=True)
    assert "\n" not in line
    assert "unexpected: first second x" in line
    assert line.endswith(", job job-1")
    assert len(line) < MAX_ANSWER_ERROR + 100


def test_a_code_without_a_message_is_named_alone() -> None:
    assert _status(_job(code="no_articles")).endswith("files 0/0, no_articles")


def test_the_paths_are_named_on_one_short_line() -> None:
    assert _paths([]) == "paths: none set"
    assert _paths(["docs/guides/**", "docs/documentation/**"]) == (
        "paths: docs/guides/**, docs/documentation/**"
    )
    assert len(_paths(["a" * 256] * 20)) == MAX_ANSWER_PATHS


def test_no_articles_names_the_paths_and_offers_add_docs_while_nothing_is_imported() -> None:
    known = KnownLibrary(id=LIBRARY, source_url="https://github.com/keycloak/keycloak")
    line = _no_articles("failed", known)
    assert line.startswith(f"failed; paths: none set; reads {READ_SUFFIXES}; ")
    assert "add_docs" in line


def test_no_articles_does_not_offer_add_docs_once_a_version_is_imported() -> None:
    known = KnownLibrary(
        id=LIBRARY, source_url="https://github.com/keycloak/keycloak", versions={"main": "abc"}
    )
    line = _no_articles("failed", known)
    assert line.startswith(f"failed; paths: none set; reads {READ_SUFFIXES}")
    assert "add_docs" not in line  # it would refuse: the paths are changed in the web UI


def test_the_suffixes_read_are_every_article_suffix() -> None:
    assert READ_SUFFIXES.startswith(".md, .mdx, .rst, .adoc, .asciidoc")
    assert READ_SUFFIXES.endswith(" (.txt only when a path names it)")
    for suffix in ARTICLE_SUFFIXES:
        assert suffix in READ_SUFFIXES


class Recorder:
    """Plays every port ``_Adder`` calls; records the commands."""

    def __init__(self, failed: list[str], gone: frozenset[str] = frozenset()) -> None:
        self.failed = failed
        self.gone = gone
        self.settings: list[UpdateLibrarySettingsCommand] = []
        self.versions: list[AddVersionCommand] = []
        self.retries: list[RetryWithPathsCommand] = []

    async def update_library_settings(
        self, command: UpdateLibrarySettingsCommand
    ) -> UpdatedLibrarySettings:
        self.settings.append(command)
        return UpdatedLibrarySettings(
            library_id=command.library,
            include_paths=command.include_paths,
            exclude_paths=command.exclude_paths,
            tag_rules=command.tag_rules,
            chunking=ChunkingIn(),
            reprocess=None,
            job_id=None,
            versions=[],
        )

    async def list_library_jobs(self, query: ListLibraryJobsQuery) -> JobList:
        assert query.state == [JobState.FAILED]
        assert query.kind == ["import"]
        return JobList.model_construct(jobs=[_job(version=v) for v in self.failed])

    async def retry_with_paths(self, command: RetryWithPathsCommand) -> RetriedImport:
        self.retries.append(command)
        queued = await self.add_version(AddVersionCommand(library=command.library, ref=command.ref))
        return RetriedImport(include_paths=command.include_paths, ref=command.ref, queued=queued)

    async def add_version(self, command: AddVersionCommand) -> AddedVersion:
        if command.ref in self.gone:
            raise UnknownRefError(command.ref)
        self.versions.append(command)
        return AddedVersion.model_construct(
            library_id=command.library, ref=command.ref, commit_sha="abcdef0123", job_id="job-2"
        )


def _adder(recorder: Recorder, known: KnownLibrary) -> _Adder:
    async def unused(*_: object) -> Never:
        raise AssertionError

    async def no_library(command: AddLibraryCommand) -> Never:
        raise AssertionError(command)

    async def no_sync(command: SyncLibraryCommand) -> Never:
        raise AssertionError(command)

    async def find(_: str) -> KnownLibrary:
        return known

    return _Adder(
        add_library=no_library,
        add_version=recorder.add_version,
        retry_with_paths=recorder.retry_with_paths,
        sync_library=no_sync,
        update_library_settings=recorder.update_library_settings,
        list_library_jobs=recorder.list_library_jobs,
        find_library=find,
        resolve_library_name=unused,
        hosts=frozenset(),
        resolve_host=unused,
    )


async def test_paths_replace_those_of_a_library_with_no_version_and_import_again() -> None:
    known = KnownLibrary(
        id=LIBRARY,
        source_url="https://github.com/keycloak/keycloak",
        include_paths=("nothing/",),
        exclude_paths=("docs/old/",),
        tag_rules=(("docs/api/**", "api"),),
    )
    recorder = Recorder(failed=["main", "main", "26.0.0"])
    lines = await _adder(recorder, known)(LIBRARY, None, ["docs/guides/", "docs/documentation/"])
    assert lines == [
        f"paths of {LIBRARY}: docs/guides/, docs/documentation/",
        f"queued {LIBRARY}@main (abcdef0), job job-2",
        f"queued {LIBRARY}@26.0.0 (abcdef0), job job-2",
    ]
    (command,) = recorder.settings
    assert command.include_paths == ["docs/guides/", "docs/documentation/"]
    assert command.exclude_paths == ["docs/old/"]
    assert [(r.pattern, r.tag) for r in command.tag_rules] == [("docs/api/**", "api")]
    assert command.chunking is None  # the stored chunking stays
    assert [v.ref for v in recorder.versions] == ["main", "26.0.0"]


async def test_a_ref_given_with_the_paths_is_the_one_imported() -> None:
    known = KnownLibrary(id=LIBRARY, source_url="https://github.com/keycloak/keycloak")
    recorder = Recorder(failed=["main"])
    lines = await _adder(recorder, known)(LIBRARY, "26.0.0", ["docs/"])
    assert lines[-1] == f"queued {LIBRARY}@26.0.0 (abcdef0), job job-2"
    assert [v.ref for v in recorder.versions] == ["26.0.0"]


async def test_paths_for_a_library_with_a_version_are_refused() -> None:
    known = KnownLibrary(
        id=LIBRARY, source_url="https://github.com/keycloak/keycloak", versions={"main": "abc"}
    )
    recorder = Recorder(failed=[])
    with pytest.raises(ValidationError, match="web UI"):
        await _adder(recorder, known)(LIBRARY, None, ["docs/"])
    assert recorder.settings == []


async def test_a_failed_ref_the_repository_no_longer_has_does_not_stop_the_others() -> None:
    known = KnownLibrary(id=LIBRARY, source_url="https://github.com/keycloak/keycloak")
    recorder = Recorder(failed=["gone", "main"], gone=frozenset({"gone"}))
    lines = await _adder(recorder, known)(LIBRARY, None, ["docs/"])
    assert lines[1:] == [
        f"not queued: {LIBRARY}@gone, unknown_ref",
        f"queued {LIBRARY}@main (abcdef0), job job-2",
    ]


async def test_unknown_explicit_ref_never_changes_paths() -> None:
    known = KnownLibrary(id=LIBRARY, source_url="https://github.com/keycloak/keycloak")
    recorder = Recorder(failed=["main"], gone=frozenset({"26.0.0", "v26.0.0"}))
    with pytest.raises(UnknownRefError):
        await _adder(recorder, known)(LIBRARY, "26.0.0", ["docs/"])
    assert recorder.settings == []
    assert recorder.versions == []
    assert [c.alternate for c in recorder.retries] == ["v26.0.0"]
