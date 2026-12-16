from dataclasses import replace

import pytest

from exactdocs.ingestion.adapters.driven.memory import (
    InMemoryJobRepository,
    InMemoryLibrarySources,
    NoIndex,
    NoRemovals,
)
from exactdocs.ingestion.dtos import AddVersionCommand
from exactdocs.ingestion.errors import (
    AmbiguousRefError,
    CommitImportedError,
    InvalidPathPatternError,
    UnknownRefError,
    VersionExistsError,
    VersionImportingError,
)
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import (
    Credential,
    ImportedRef,
    ImportSource,
    JobId,
    PathSelection,
    RefKind,
    RemoteRef,
    RemoteRefs,
    RepositoryUrl,
    TagRule,
)
from exactdocs.ingestion.module import IngestionModule
from exactdocs_kernel import NotFoundError, SystemClock
from unfinished_jobs import UnfinishedOnly, finished_imports

MAIN, OLD, NEW = "a" * 40, "b" * 40, "c" * 40
REFS = RemoteRefs(
    default_branch="main",
    refs=(
        RemoteRef(name="refs/heads/main", sha=MAIN),
        RemoteRef(name="refs/tags/v1.3.0", sha=OLD),
        RemoteRef(name="refs/tags/v1.4.0", sha=NEW),
        RemoteRef(name="refs/heads/v1.4.0", sha=MAIN),
        RemoteRef(name="refs/heads/same", sha=NEW),
        RemoteRef(name="refs/tags/v2.0.0", sha="e" * 7 + "1" * 33),
        RemoteRef(name="refs/tags/v2.0.1", sha="e" * 7 + "2" * 33),
    ),
)
SOURCE = ImportSource(
    url=RepositoryUrl.parse("https://github.com/Acme/Orders"),
    selection=PathSelection(include=("docs/**",), exclude=("docs/archive/**",)),
    tag_rules=TagRule.many([("docs/api/**", "api")]),
)
EXISTING = [ImportedRef(ref="v1.4.0", kind=RefKind.TAG, commit_sha=NEW)]


class FakeRemote:
    listings = 0

    async def host_key_fingerprint(self, repository: RepositoryUrl) -> str | None:
        del repository
        return None

    async def list_refs(
        self, repository: RepositoryUrl, *patterns: str, credential: Credential | None = None
    ) -> RemoteRefs:
        del repository, patterns, credential
        self.listings += 1
        return REFS


async def _run(job: object, progress: object, /) -> None: ...


@pytest.fixture
def jobs() -> InMemoryJobRepository:
    return InMemoryJobRepository()


@pytest.fixture
def sources():
    return InMemoryLibrarySources(
        sources={"/acme/orders": SOURCE}, versions={"/acme/orders": EXISTING}
    )


@pytest.fixture
def remote():
    return FakeRemote()


@pytest.fixture
def module(jobs: InMemoryJobRepository, sources, remote) -> IngestionModule:
    class Settings:
        async def save(self, library, selection, tag_rules, chunking):
            sources.sources[library] = replace(
                await sources.get(library),
                selection=selection,
                tag_rules=tag_rules,
                chunking=chunking,
            )

    class _None:
        async def is_taken(self, library_id: str) -> bool:
            del library_id
            return False

        async def add(self, library: object) -> str:
            raise NotImplementedError

        async def discard(self, library_id: str) -> None:
            raise NotImplementedError

    return IngestionModule.build(
        jobs=jobs,
        clock=SystemClock(),
        remote=remote,
        library_ids=_None(),
        libraries=_None(),
        removals=NoRemovals(),
        index=NoIndex(),
        sources=sources,
        settings=Settings(),
        handlers={
            JobKind.IMPORT: _run,
            JobKind.RECHUNK: _run,
            JobKind.REPROCESS: _run,
            JobKind.RETAG: _run,
        },
    )


async def test_a_tag_is_pinned_and_its_import_queued(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    added = await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))

    assert (added.library_id, added.ref, added.ref_kind, added.commit_sha) == (
        "/acme/orders",
        "v1.3.0",
        "tag",
        OLD,
    )
    job = await jobs.get(JobId(added.job_id))
    assert job is not None
    assert (job.kind, job.library, job.version, job.commit_sha, job.ref_kind) == (
        JobKind.IMPORT,
        "/acme/orders",
        "v1.3.0",
        OLD,
        RefKind.TAG,
    )


async def test_a_short_sha_becomes_the_full_one(module: IngestionModule) -> None:
    added = await module.add_version(AddVersionCommand(library="/acme/orders", ref=OLD[:9]))

    assert (added.ref, added.ref_kind) == (OLD, "commit")


async def test_a_ref_the_library_has_is_refused_and_queues_nothing(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    with pytest.raises(VersionExistsError) as error:
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.4.0"))

    assert error.value.code == "version_exists"
    assert not await jobs.list_for_library("/acme/orders")


async def test_an_import_in_progress_for_the_ref_is_refused(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))

    with pytest.raises(VersionImportingError) as error:
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))

    assert error.value.code == "version_importing"
    assert len(await jobs.list_for_library("/acme/orders")) == 1


async def test_a_finished_import_does_not_block_the_ref(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    first = await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))
    job = await jobs.get(JobId(first.job_id))
    assert job is not None
    await jobs.save(job.failed("boom", job.created_at))

    again = await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))

    assert again.job_id != first.job_id


@pytest.mark.parametrize("jobs", [UnfinishedOnly.of(finished_imports("/acme/orders", 500))])
async def test_a_busy_ref_is_told_from_the_unfinished_jobs_alone(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))

    with pytest.raises(VersionImportingError):
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.3.0"))
    accepted = await module.add_version(AddVersionCommand(library="/acme/orders", ref="main"))

    assert accepted.job_id in jobs.jobs
    assert len(await jobs.list_unfinished_for_library("/acme/orders")) == 2


async def test_a_sha_that_is_already_a_version_is_refused_naming_it(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    with pytest.raises(CommitImportedError) as error:
        await module.add_version(AddVersionCommand(library="/acme/orders", ref=NEW[:9]))

    assert (error.value.code, error.value.ref) == ("commit_already_imported", "v1.4.0")
    assert not await jobs.list_for_library("/acme/orders")


async def test_a_branch_at_an_imported_commit_is_still_its_own_version(
    module: IngestionModule,
) -> None:
    added = await module.add_version(AddVersionCommand(library="/acme/orders", ref="same"))

    assert (added.ref, added.commit_sha) == ("same", NEW)


async def test_a_tag_that_shadows_a_branch_is_one_version(module: IngestionModule) -> None:
    # "v1.4.0" is both a tag and a branch (REFS); the tag wins and the library has it already
    with pytest.raises(VersionExistsError):
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="v1.4.0"))


async def test_refs_are_case_sensitive(module: IngestionModule) -> None:
    with pytest.raises(UnknownRefError):
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="V1.3.0"))


async def test_an_unknown_ref_queues_nothing(
    module: IngestionModule, jobs: InMemoryJobRepository
) -> None:
    with pytest.raises(UnknownRefError):
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="v9.9.9"))

    assert not await jobs.list_for_library("/acme/orders")


async def test_an_ambiguous_short_sha_is_refused(module: IngestionModule) -> None:
    with pytest.raises(AmbiguousRefError):
        await module.add_version(AddVersionCommand(library="/acme/orders", ref="e" * 7))


async def test_an_unknown_library_is_not_found(module: IngestionModule) -> None:
    with pytest.raises(NotFoundError):
        await module.add_version(AddVersionCommand(library="/acme/nope", ref="v1.3.0"))


def retry(ref: str) -> AddVersionCommand:
    return AddVersionCommand(
        library="/acme/orders", ref=ref, include_paths=["./guides/", "guides/"]
    )


async def test_missing_ref_leaves_settings_and_jobs_untouched(module, jobs, sources, remote):
    sources.versions.clear()
    with pytest.raises(UnknownRefError):
        await module.add_version(retry("9.0.0"))
    assert remote.listings == 1
    assert await sources.get("/acme/orders") == SOURCE
    assert not await jobs.list_for_library("/acme/orders")


async def test_retry_resolves_the_ref_once_and_queues_that_commit(module, jobs, sources, remote):
    sources.versions.clear()
    result = await module.add_version(retry("v1.3.0"))
    assert remote.listings == 1
    assert result.ref == "v1.3.0"
    [job] = await jobs.list_for_library("/acme/orders")
    assert (job.version, job.commit_sha) == ("v1.3.0", OLD)
    assert await sources.get("/acme/orders") == replace(
        SOURCE, selection=replace(SOURCE.selection, include=("guides/",))
    )


@pytest.mark.parametrize(
    "failure", [RuntimeError("queue unavailable"), VersionImportingError("/acme/orders", "main")]
)
async def test_retry_restores_the_original_paths_when_the_import_queue_fails(
    module, jobs, sources, monkeypatch, failure
):
    sources.versions.clear()

    async def unavailable(*_args, **_kwargs):
        assert (await sources.get("/acme/orders")).selection.include == ("guides/",)
        raise failure

    monkeypatch.setattr(type(jobs), "add", unavailable)
    with pytest.raises(type(failure)) as caught:
        await module.add_version(retry("main"))
    assert caught.value is failure
    assert await sources.get("/acme/orders") == SOURCE
    assert not await jobs.list_for_library("/acme/orders")


async def test_busy_explicit_retry_never_saves_paths(module, jobs, sources):
    sources.versions.clear()
    await module.add_version(AddVersionCommand(library="/acme/orders", ref="main"))
    with pytest.raises(VersionImportingError):
        await module.add_version(retry("main"))
    assert await sources.get("/acme/orders") == SOURCE
    assert len(await jobs.list_for_library("/acme/orders")) == 1


async def test_invalid_retry_paths_do_not_contact_the_remote(module, sources, jobs, remote):
    sources.versions.clear()
    command = AddVersionCommand(library="/acme/orders", ref="main", include_paths=["../docs/"])
    with pytest.raises(InvalidPathPatternError):
        await module.add_version(command)
    assert remote.listings == 0
    assert await sources.get("/acme/orders") == SOURCE
    assert not await jobs.list_for_library("/acme/orders")
