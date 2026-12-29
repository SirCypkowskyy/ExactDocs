"""``ImportVersionUseCase`` over fake ports: what is stored, in which order, and what is undone."""

import asyncio
import codecs
import errno
import itertools
import os
import threading
from collections.abc import AsyncGenerator, Callable, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

import pytest
from markdown_it import MarkdownIt
from markdown_it.token import Token
from markdown_it.utils import EnvType

from exactdocs.ingestion import ImportExtras, ImportLimits, TagLocks, import_job
from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.markup.docbook import DocBookConverter, DocBookIndexer
from exactdocs.ingestion.adapters.driven.markup.docfx import DocfxIncludes
from exactdocs.ingestion.adapters.driven.markup.restructuredtext import RestructuredTextConverter
from exactdocs.ingestion.adapters.driven.memory import (
    InMemoryCheckpoints,
    InMemoryCredentialVault,
    InMemoryJobRepository,
    InMemoryLibrarySources,
    NoCopier,
    NoStoredTags,
)
from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser
from exactdocs.ingestion.constants import (
    LOGO_FILES,
    MAX_INCLUDES,
    MAX_INSTRUCTION_DIRS,
    MAX_INSTRUCTION_FILE_BYTES,
    MAX_JOB_NOTES,
    MAX_JOB_PROBLEMS,
    MAX_LOGO_BYTES,
    MAX_README_LOGOS,
    MAX_WANTED_IMAGES,
    PARSER_VERSION,
)
from exactdocs.ingestion.constants._models import MAX_FILE_SECONDS
from exactdocs.ingestion.errors import (
    CheckoutUnreadableError,
    CredentialsRequiredError,
    FilesOverBudgetError,
    ImportNotPinnedError,
    ImportTooLargeError,
    NoArticlesError,
    NotAGitRepositoryError,
    RepositoryAuthRequiredError,
    RepositoryTooLargeError,
    RepositoryUnreachableError,
)
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import (
    AccessToken,
    ArticleChunk,
    ChunkingConfig,
    ConvertedArticle,
    Credential,
    FetchedFile,
    GitRename,
    ImportedRef,
    ImportedVersion,
    ImportSource,
    InstructionPolicy,
    Job,
    JobId,
    ParsedArticle,
    PathSelection,
    ProblemCode,
    ProjectLogo,
    ProposedId,
    ReadmeSummary,
    RefKind,
    RepositoryHost,
    RepositoryUrl,
    StoredArticle,
    TagRule,
    git_blob_sha,
    instruction_candidates,
    parse_article,
)
from exactdocs.ingestion.models._articles._parsing import _time_limit as time_limit_code
from exactdocs.ingestion.ports import (
    GuidancePolicy,
    IncludedFiles,
    IncludeExpander,
    LibraryLogos,
    MarkupConverter,
    MarkupIndexer,
    ReadmeParser,
    RenameSource,
    RepositoryFiles,
)
from exactdocs.ingestion.use_cases import (
    ImportVersionUseCase,
    MarkupReaders,
    RunNextJobUseCase,
    Skip,
)
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._parsing import _articles as parsing_code
from exactdocs.ingestion.use_cases._imports._reading._files import decode_text
from exactdocs.ingestion.use_cases._imports._version import _reading as reading_code
from exactdocs.ingestion.use_cases._jobs._execution import _progress as progress_code
from exactdocs_kernel import SystemClock

PARSER = MarkdownReadmeParser()
"""The README parser imports use (#887)."""

SHA = "a" * 40
URL = RepositoryUrl(
    url="https://example.com/acme/docs", host_kind=RepositoryHost.GIT, library_id=ProposedId("/a/b")
)
AUTH = "---\ntags: [auth]\n---\n# Auth\n\nTokens.\n\n## Issue\n\nIssue a token.\n"
INSTALL = "# Install\n\nRun it.\n"


@dataclass(slots=True)
class Checkout:
    """A fake ``GitGateway`` that writes ``files`` into the folder it yields."""

    files: Mapping[str, bytes]
    links: Mapping[str, str] = field(default_factory=dict)
    elsewhere: Mapping[str, bytes] = field(default_factory=dict)
    """Files only ``fetch_files`` can bring: they are outside the selected paths."""
    extra: list[tuple[list[str], int]] = field(default_factory=list)
    error: Exception | None = None
    fetched: list[tuple[str, str, list[str]]] = field(default_factory=list)
    credentials: list[Credential | None] = field(default_factory=list)
    tmp: Path | None = None
    after_write: Callable[[Path], None] = lambda _: None
    open: bool = False  # inside ``fetch``
    bounded: bool = False  # ``fetch_files`` raises when its files add up to more than max_bytes
    fetch_limit: int | None = None  # ``EXACTDOCS_MAX_FETCH_BYTES``, for ``fetch_files``
    tree_bytes: int = 0  # what every ``fetch_files`` holds besides its files: trees, index
    no_file_error: Exception | None = None  # what a ``fetch_files`` of no file raises
    left: tuple[str, ...] = ()  # what ``left_out`` names: paths the disk could not hold apart

    def left_out(self, folder: Path) -> tuple[str, ...]:
        del folder
        return self.left

    @asynccontextmanager
    async def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs=(),
        credential: Credential | None = None,
    ) -> AsyncGenerator[Path]:
        del repository, selection
        self.credentials.append(credential)
        self.fetched.append((commit_sha, "", list(refs)))
        if self.error:
            raise self.error
        assert self.tmp is not None
        for name, data in self.files.items():
            (self.tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / name).write_bytes(data)
        for name, target in self.links.items():
            (self.tmp / name).symlink_to(target)
        self.after_write(self.tmp)
        self.open = True
        try:
            yield self.tmp
        finally:
            self.open = False

    @asynccontextmanager
    async def fetch_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs=(),
        credential: Credential | None = None,
    ) -> AsyncGenerator[Path]:
        del repository, commit_sha, refs, credential
        self.extra.append((list(paths), max_bytes))
        assert self.tmp is not None
        if self.no_file_error is not None and not paths:
            raise self.no_file_error
        size = sum(len(self.elsewhere.get(n, b"")) for n in paths)
        if self.fetch_limit is not None and self.tree_bytes + size > self.fetch_limit:
            raise RepositoryTooLargeError(self.fetch_limit)  # the admin's limit tripped
        if self.bounded and size > max_bytes:
            raise FilesOverBudgetError(max_bytes)  # what the real gateway's watchdog does
        folder = self.tmp / f"second{len(self.extra)}"  # one per call
        folder.mkdir()
        for name in paths:
            if name in self.elsewhere:
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_bytes(self.elsewhere[name])
        yield folder


class Sources:
    def __init__(
        self,
        selection: PathSelection,
        rules: tuple[TagRule, ...] = (),
        imported: Sequence[ImportedRef] = (),
        earlier: Sequence[GitRename] = (),
    ) -> None:
        self.source = ImportSource(url=URL, selection=selection, tag_rules=rules)
        self.imported = list(imported)
        self.earlier = list(earlier)

    async def renames_of(self, library: str, ref: str) -> list[GitRename]:
        del library, ref
        return self.earlier

    async def get(self, library: str) -> ImportSource:
        del library
        return self.source

    async def imported_versions(self, library: str) -> list[ImportedRef]:
        del library
        return self.imported


@dataclass(slots=True)
class Side:
    """Plays the catalog (``VersionPublisher``) or retrieval (``ChunkIndex``), sharing one log."""

    name: str
    log: list[str]
    stored: list[ImportedVersion] = field(default_factory=list)
    described: list[tuple[str, str, str | None, str | None]] = field(default_factory=list)
    rules: list[tuple[str, ...]] = field(default_factory=list)
    known_sets: dict[str, tuple[ArticleChunk, ...]] = field(default_factory=dict)
    known_calls: list[int] = field(default_factory=list)
    fail_at: str | None = None
    hang_at: str | None = None
    broken_discard: bool = False
    manual_tags: dict[str, tuple[str, ...]] = field(default_factory=dict)
    reached: asyncio.Event = field(default_factory=asyncio.Event)
    replaced: list[tuple[str, str, tuple[GitRename, ...]]] = field(default_factory=list)
    serving: bool = True

    async def _step(self, step: str) -> None:
        self.log.append(f"{self.name} {step}")
        if self.fail_at == step:
            raise RuntimeError(step)
        if self.hang_at == step:
            self.reached.set()
            await asyncio.Event().wait()

    async def store(self, version: ImportedVersion) -> str:
        await self._step("store")
        self.stored.append(version)
        return "m1"

    async def activate(self, manifest_id: str) -> None:
        await self._step(f"activate {manifest_id}")

    async def apply_manual_tags(self, manifest_id: str) -> dict[str, tuple[str, ...]]:
        await self._step(f"apply_manual_tags {manifest_id}")
        return dict(self.manual_tags)

    async def replace_renames(
        self, library: str, ref: str, *, from_ref: str, renames: Sequence[GitRename]
    ) -> dict[str, dict[str, tuple[str, ...]]]:
        del library
        await self._step(f"replace_renames {ref}")
        self.replaced.append((ref, from_ref, tuple(renames)))
        if not self.serving:
            return {}
        # The renewed version and a later one that follows its map; one without manual tags.
        return {
            f"active {ref}": dict(self.manual_tags),
            "later": dict(self.manual_tags),
            "none": {},
        }

    async def retag(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> None:
        await self._step(f"retag {manifest_id} {sorted(tags)}")

    async def describe(
        self,
        *,
        library: str,
        ref: str,
        title: str | None,
        description: str | None,
        rules: Sequence[str],
    ) -> None:
        await self._step("describe")
        self.described.append((library, ref, title, description))
        self.rules.append(tuple(rules))

    async def known(
        self, config_hash: str, blob_shas: Sequence[str]
    ) -> Mapping[str, tuple[ArticleChunk, ...]]:
        del config_hash
        self.known_calls.append(len(blob_shas))
        return {sha: self.known_sets[sha] for sha in blob_shas if sha in self.known_sets}

    async def index(self, manifest_id: str, version: ImportedVersion) -> None:
        del version
        await self._step(f"index {manifest_id}")

    async def remove(self, manifest_ids: Sequence[str]) -> None:
        raise NotImplementedError

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        self.log.append(f"{self.name} discard {manifest_id} {library}")
        if self.broken_discard:
            raise OSError(manifest_id, library)


class CountingChunker:
    """The real chunker; it raises on the articles at ``failing`` (one bad file, as in #430)."""

    def __init__(self) -> None:
        self.inner = MarkdownChunker()
        self.chunked: list[str] = []
        self.config_hash = self.inner.config_hash
        self.failing: set[str] = set()
        self.error: Exception = IndexError("list index out of range")

    def configured(self, config: ChunkingConfig) -> Self:
        self.inner = self.inner.configured(config)
        self.config_hash = self.inner.config_hash
        return self

    def chunk(self, article: ParsedArticle) -> Sequence[ArticleChunk]:
        self.chunked.append(article.path)
        if article.path in self.failing:
            raise self.error
        return self.inner.chunk(article)


@dataclass(slots=True)
class Stored:
    """A fake ``StoredArticleSource``: what earlier imports stored, by path, blob and parser."""

    articles: dict[tuple[str, str, int], StoredArticle] = field(default_factory=dict)
    asked: list[int] = field(default_factory=list)

    def keep(self, version: ImportedVersion, parser_version: int = PARSER_VERSION) -> Self:
        for a in version.articles:
            self.articles[a.path, a.blob_sha, parser_version] = StoredArticle(
                path=a.path,
                blob_sha=a.blob_sha,
                title=a.title,
                front_matter=a.front_matter,
                content=a.content,
            )
        return self

    async def find(
        self, library: str, ref: str, parser_version: int, files: Sequence[tuple[str, str]]
    ) -> list[StoredArticle]:
        assert (library, ref) == ("/a/b", "v1")
        self.asked.append(len(files))
        keys = [(path, sha, parser_version) for path, sha in files]
        return [self.articles[key] for key in keys if key in self.articles]


@dataclass(slots=True)
class Progress:
    reports: list[tuple[int, int]] = field(default_factory=list)
    problems: list[tuple[str, str, str]] = field(default_factory=list)
    counts: list[tuple[int, int]] = field(default_factory=list)
    parses: list[tuple[int, int]] = field(default_factory=list)

    async def chunking(self, *, chunked: int, reused: int) -> None:
        self.counts.append((chunked, reused))

    async def parsing(self, *, parsed: int, taken: int) -> None:
        self.parses.append((parsed, taken))

    async def report(self, *, done: int, total: int) -> None:
        self.reports.append((done, total))

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        self.problems.append((path, code, reason))


def make_job(
    version: str | None = "v1", commit: str | None = SHA, kind: RefKind | None = RefKind.TAG
) -> Job:
    return Job.queued(
        job_id=JobId("j1"),
        kind="import",  # ty: ignore[invalid-argument-type]
        library="/a/b",
        version=version,
        commit_sha=commit,
        ref_kind=kind,
        now=datetime(2026, 1, 1, tzinfo=UTC),
    )


@dataclass(slots=True)
class World:
    run: ImportVersionUseCase
    gateway: Checkout
    catalog: Side
    chunks: Side
    chunker: CountingChunker
    progress: Progress

    @property
    def log(self) -> list[str]:
        return self.catalog.log


@pytest.fixture
def world(tmp_path: Path) -> World:
    return build_world(
        tmp_path, {"docs/auth.md": AUTH.encode(), "docs/install.md": INSTALL.encode()}
    )


def build_world(
    tmp_path: Path,
    files: Mapping[str, bytes],
    *,
    selection: PathSelection | None = None,
    rules: tuple[TagRule, ...] = (),
    max_bytes: int = 2**20,
    max_import_bytes: int = 2**30,
    max_image_bytes: int = 2**20,
    max_images_bytes: int = 2**30,
    elsewhere: Mapping[str, bytes] | None = None,
    links: Mapping[str, str] | None = None,
    after_write: Callable[[Path], None] = lambda _: None,
    vault: InMemoryCredentialVault | None = None,
    kind: JobKind = JobKind.IMPORT,
    renames: RenameSource | None = None,
    imported: Sequence[ImportedRef] = (),
    earlier: Sequence[GitRename] = (),
    stored: Stored | None = None,
    guidance: GuidancePolicy | None = None,
    reader: RepositoryFiles | None = None,
    converters: Sequence[MarkupConverter] = (),
    includes: IncludeExpander | None = None,
    indexers: Sequence[MarkupIndexer] = (),
    readme: ReadmeParser = PARSER,
    logos: LibraryLogos | None = None,
) -> World:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    gateway = Checkout(files, links or {}, elsewhere or {}, tmp=checkout, after_write=after_write)
    log: list[str] = []
    catalog, chunks, chunker = Side("catalog", log), Side("chunks", log), CountingChunker()
    handlers, _ = import_job(
        gateway=gateway,
        chunker=chunker,
        sources=Sources(selection or PathSelection.of(["docs/"]), rules, imported, earlier),
        versions=catalog,
        index=chunks,
        vault=vault,
        limits=ImportLimits(
            max_article_bytes=max_bytes,
            max_import_bytes=max_import_bytes,
            max_image_bytes=max_image_bytes,
            max_images_bytes=max_images_bytes,
        ),
        renames=renames,
        stored=stored,
        tag_locks=TagLocks(),
        imported_tags=NoStoredTags(),
        copier=NoCopier(),
        extras=ImportExtras(files=reader, guidance=guidance, logos=logos),
        markup=MarkupReaders(
            converters=converters, includes=includes, indexers=indexers, readme=readme
        ),
    )
    run = handlers[kind]
    return World(run, gateway, catalog, chunks, chunker, Progress())  # ty: ignore[invalid-argument-type]


async def test_a_version_is_stored_indexed_then_activated_and_progress_counts_files(
    world: World,
) -> None:
    await world.run(make_job(), world.progress)

    assert world.log == [
        "catalog store",
        "chunks index m1",
        "catalog apply_manual_tags m1",
        "catalog activate m1",
        "catalog describe",
    ]
    (version,) = world.catalog.stored
    assert (version.library, version.ref, version.kind, version.commit_sha) == (
        "/a/b",
        "v1",
        RefKind.TAG,
        SHA,
    )
    assert [a.path for a in version.articles] == ["docs/auth.md", "docs/install.md"]
    auth = version.articles[0]
    assert (auth.title, auth.tags, auth.blob_sha) == (
        "Auth",
        ("auth",),
        git_blob_sha(AUTH.encode()),
    )
    assert [c.heading_path for c in auth.chunks] == [("Auth",), ("Auth", "Issue")]
    assert world.progress.reports == [(0, 2), (1, 2), (2, 2)]
    assert world.gateway.fetched == [(SHA, "", ["refs/tags/v1"])]


@pytest.mark.parametrize("kind", [JobKind.IMPORT, JobKind.REFRESH])
async def test_an_import_and_a_refresh_fetch_with_the_librarys_stored_credential(
    tmp_path: Path, kind: JobKind
) -> None:
    token = AccessToken(token="ghp_s3cretvalue")
    vault = InMemoryCredentialVault(
        credentials={"/a/b": token, "/other/lib": AccessToken(token="nope")}
    )
    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode()}, vault=vault, kind=kind)

    await world.run(make_job(), world.progress)

    assert world.gateway.credentials == [token]


@pytest.mark.parametrize("kind", [JobKind.IMPORT, JobKind.REFRESH])
async def test_a_public_library_is_fetched_without_a_credential(
    tmp_path: Path, kind: JobKind
) -> None:
    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode()}, kind=kind)

    await world.run(make_job(), world.progress)

    assert world.gateway.credentials == [None]


@pytest.mark.parametrize("kind", [JobKind.IMPORT, JobKind.REFRESH])
async def test_an_unreadable_credential_fails_the_job_before_any_fetch(
    tmp_path: Path, kind: JobKind
) -> None:
    class Unreadable(InMemoryCredentialVault):
        async def load(self, library: str, scope: str) -> Credential | None:
            del library, scope
            raise CredentialsRequiredError

    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode()}, vault=Unreadable(), kind=kind)

    with pytest.raises(CredentialsRequiredError):
        await world.run(make_job(), world.progress)

    assert world.gateway.fetched == []
    assert world.log == []


README = b"# Acme\n\nA payments SDK.\n"


async def test_the_root_readme_is_offered_after_activation_even_outside_the_selection(
    tmp_path: Path,
) -> None:
    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode(), "README.md": README})

    await world.run(make_job(), world.progress)

    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]
    assert world.catalog.described == [("/a/b", "v1", "Acme", "A payments SDK.")]
    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/auth.md"]


async def test_readme_md_wins_over_readme_mdx(tmp_path: Path) -> None:
    files = {"docs/a.md": INSTALL.encode(), "README.mdx": b"# Mdx\n", "README.md": b"# Md\n"}
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", "Md", None)]


@pytest.mark.parametrize(
    "readme", [None, b"\xff\xfe not utf-8", b"x" * 3000], ids=["missing", "not-utf8", "too-big"]
)
async def test_an_unusable_readme_is_offered_as_empty(tmp_path: Path, readme: bytes | None) -> None:
    files = {"docs/a.md": INSTALL.encode()} | ({} if readme is None else {"README.md": readme})
    world = build_world(tmp_path, files, max_bytes=2048)

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", None, None)]


CONTEXT7 = (
    b'{"projectTitle": "Acme SDK", "description": "From context7.", "rules": ["Use v2 client"]}'
)


async def test_context7_json_wins_over_the_readme_and_brings_its_rules(tmp_path: Path) -> None:
    files = {"docs/a.md": INSTALL.encode(), "README.md": README, "context7.json": CONTEXT7}
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", "Acme SDK", "From context7.")]
    assert world.catalog.rules == [("Use v2 client",)]
    assert world.progress.problems == []
    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/a.md"]


async def test_the_readme_fills_what_context7_json_leaves_out(tmp_path: Path) -> None:
    files = {"docs/a.md": INSTALL.encode(), "README.md": README, "context7.json": b"{}"}
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", "Acme", "A payments SDK.")]
    assert world.catalog.rules == [()]


@pytest.mark.parametrize(
    "context7", [b"{not json", b'{"rules": "Use v2 client"}', b"\xff\xfe", b"[]"]
)
async def test_an_invalid_context7_json_is_a_warning_and_ignored(
    tmp_path: Path, context7: bytes
) -> None:
    files = {"docs/a.md": INSTALL.encode(), "README.md": README, "context7.json": context7}
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", "Acme", "A payments SDK.")]
    assert world.catalog.rules == [()]
    ((path, code, reason),) = world.progress.problems
    assert (path, code) == ("context7.json", ProblemCode.CONTEXT7)
    assert reason.startswith("context7.json is ignored: ")
    assert not ProblemCode.CONTEXT7.is_skip


async def test_dropped_previous_versions_are_listed_and_the_file_still_applies(
    tmp_path: Path,
) -> None:
    context7 = b'{"rules": ["Use v2 client"], "previousVersions": [{"tag": "--x"}, {"tag": "v1"}]}'
    files = {"docs/a.md": INSTALL.encode(), "context7.json": context7}
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert world.catalog.rules == [("Use v2 client",)]
    ((path, code, reason),) = world.progress.problems
    assert (path, code) == ("context7.json", ProblemCode.CONTEXT7)
    assert reason.startswith("previousVersions: an entry is left out")


async def test_a_context7_json_that_is_a_link_is_ignored(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.md": INSTALL.encode(), "secret.json": CONTEXT7},
        links={"context7.json": "secret.json"},
    )

    await world.run(make_job(), world.progress)

    assert world.catalog.rules == [()]
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("context7.json", ProblemCode.CONTEXT7)
    ]


async def test_manual_tags_reach_the_chunks_before_the_version_is_activated(
    world: World,
) -> None:
    world.catalog.manual_tags = {"docs/install.md": ("install", "onboarding")}

    await world.run(make_job(), world.progress)

    assert world.log[1:5] == [
        "chunks index m1",
        "catalog apply_manual_tags m1",
        "chunks retag m1 ['docs/install.md']",
        "catalog activate m1",
    ]


async def test_a_failing_retag_discards_the_version(world: World) -> None:
    world.catalog.manual_tags = {"docs/install.md": ("onboarding",)}
    world.chunks.fail_at = "retag m1 ['docs/install.md']"

    with pytest.raises(RuntimeError):
        await world.run(make_job(), world.progress)

    assert "catalog activate m1" not in world.log
    assert [e for e in world.log if " discard " in e] == [
        "chunks discard m1 /a/b",
        "catalog discard m1 /a/b",
    ]


async def test_a_catalog_that_refuses_the_readme_does_not_fail_the_import(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode(), "README.md": README})
    world.catalog.fail_at = "describe"

    await world.run(make_job(), world.progress)

    assert world.log == [
        "catalog store",
        "chunks index m1",
        "catalog apply_manual_tags m1",
        "catalog activate m1",
        "catalog describe",
    ]


async def test_nothing_is_offered_when_the_import_fails(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode(), "README.md": README})
    world.chunks.fail_at = "index m1"

    with pytest.raises(RuntimeError):
        await world.run(make_job(), world.progress)

    assert world.catalog.described == []


async def test_rule_tags_come_before_front_matter_tags(tmp_path: Path) -> None:
    world = build_world(
        tmp_path, {"docs/auth.md": AUTH.encode()}, rules=(TagRule.of("docs/**", "Api"),)
    )

    await world.run(make_job(), world.progress)

    assert world.catalog.stored[0].articles[0].tags == ("api", "auth")


async def test_a_blob_that_was_chunked_before_is_not_chunked_again(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": AUTH.encode(), "docs/b.md": INSTALL.encode()})
    known = tuple(MarkdownChunker().chunk(_parsed(AUTH)))
    world.chunks.known_sets[git_blob_sha(AUTH.encode())] = known

    await world.run(make_job(), world.progress)

    assert world.chunker.chunked == ["docs/b.md"]  # only the blob nobody chunked
    assert world.catalog.stored[0].articles[0].chunks == known
    assert world.progress.counts == [(1, 1)]  # b.md chunked now, a.md reused


async def test_known_chunk_sets_are_asked_for_in_batches_not_per_file(tmp_path: Path) -> None:
    files = {f"docs/{i}.md": f"# Doc {i}\n\ntext {i}\n".encode() for i in range(1100)}
    world = build_world(tmp_path, files)
    world.run = replace(world.run, batch_files=len(files))  # one step for every file

    await world.run(make_job(), world.progress)

    assert world.chunks.known_calls == [500, 500, 100]


async def test_two_files_with_the_same_bytes_are_chunked_once(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode(), "docs/b.md": INSTALL.encode()})

    await world.run(make_job(), world.progress)

    assert world.chunker.chunked == ["docs/a.md"]
    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/a.md", "docs/b.md"]


def _parsed(text: str) -> ParsedArticle:
    return parse_article("docs/a.md", text)


async def test_a_fetch_that_fails_stores_nothing(world: World) -> None:
    world.gateway.error = RepositoryUnreachableError("connection refused")

    with pytest.raises(RepositoryUnreachableError):
        await world.run(make_job(), world.progress)

    assert world.log == []


@pytest.mark.parametrize("kind", [JobKind.IMPORT, JobKind.REFRESH])
async def test_an_auth_demand_without_a_credential_means_the_repository_is_gone_or_private(
    tmp_path: Path, kind: JobKind
) -> None:
    # GitHub answers a deleted repository with 401, not 404, so it does not reveal private ones.
    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode()}, kind=kind)
    world.gateway.error = RepositoryAuthRequiredError()

    with pytest.raises(NotAGitRepositoryError):
        await world.run(make_job(), world.progress)


async def test_an_auth_demand_with_a_stored_credential_stays_an_auth_failure(
    tmp_path: Path,
) -> None:
    vault = InMemoryCredentialVault(credentials={"/a/b": AccessToken(token="ghp_revoked")})
    world = build_world(tmp_path, {"docs/auth.md": AUTH.encode()}, vault=vault)
    world.gateway.error = RepositoryAuthRequiredError()

    with pytest.raises(RepositoryAuthRequiredError):
        await world.run(make_job(), world.progress)


@pytest.mark.parametrize("failing", ["store", "index m1", "apply_manual_tags m1", "activate m1"])
async def test_a_failure_before_activation_discards_chunks_then_manifest(
    world: World, failing: str
) -> None:
    (world.chunks if failing.startswith("index") else world.catalog).fail_at = failing

    with pytest.raises(RuntimeError):
        await world.run(make_job(), world.progress)

    pending = "None" if failing == "store" else "m1"
    discards = [e for e in world.log if " discard " in e]
    assert discards == [f"chunks discard {pending} /a/b", f"catalog discard {pending} /a/b"]
    assert ("catalog activate m1" in world.log) == (failing == "activate m1")


@pytest.mark.parametrize("hanging", ["store", "index m1", "activate m1"])
async def test_a_cancelled_import_discards_chunks_then_manifest(world: World, hanging: str) -> None:
    side = world.chunks if hanging.startswith("index") else world.catalog
    side.hang_at = hanging
    task = asyncio.create_task(world.run(make_job(), world.progress))
    await side.reached.wait()

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(5):  # the clean-up outlives the cancelled task
        await asyncio.sleep(0)

    pending = "None" if hanging == "store" else "m1"
    discards = [e for e in world.log if " discard " in e]
    assert discards == [f"chunks discard {pending} /a/b", f"catalog discard {pending} /a/b"]


async def test_a_failing_chunk_discard_still_discards_the_manifest(world: World) -> None:
    world.catalog.fail_at = "activate m1"
    world.chunks.broken_discard = True

    with pytest.raises(RuntimeError, match="activate m1"):  # the cause, not the clean-up error
        await world.run(make_job(), world.progress)

    assert "catalog discard m1 /a/b" in world.log


async def test_a_selection_without_articles_publishes_nothing(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"elsewhere/readme.md": b"# x"})

    with pytest.raises(NoArticlesError):
        await world.run(make_job(), world.progress)

    assert world.log == []


async def test_files_that_cannot_be_read_are_skipped_with_a_reason(tmp_path: Path) -> None:
    secret = tmp_path / "secret.md"
    secret.write_text("# do not import me")
    world = build_world(
        tmp_path,
        {
            "docs/ok.md": INSTALL.encode(),
            "docs/latin1.md": "caf\xe9".encode("latin-1"),
            "docs/utf16.md": "# caf\xe9".encode("utf-16"),
            "docs/binary.md": b"\x89PNG\0\0",
            "docs/undecodable.md": b"caf\x81",
            "docs/big.md": b"x" * 100,
        },
        links={"docs/link.md": str(secret)},
        max_bytes=50,
    )

    await world.run(make_job(), world.progress)

    articles = {a.path: a for a in world.catalog.stored[0].articles}
    assert sorted(articles) == ["docs/latin1.md", "docs/ok.md", "docs/utf16.md"]
    assert "caf\xe9" in articles["docs/latin1.md"].content
    assert "caf\xe9" in articles["docs/utf16.md"].content
    assert {path: code for path, code, _ in world.progress.problems} == {
        "docs/big.md": ProblemCode.TOO_LARGE,
        "docs/binary.md": ProblemCode.BINARY,
        "docs/undecodable.md": ProblemCode.UNDECODABLE,
        "docs/link.md": ProblemCode.NOT_A_FILE,
    }
    assert ("docs/big.md", ProblemCode.TOO_LARGE, "larger than 50 bytes") in world.progress.problems
    assert world.progress.reports[-1] == (7, 7)  # skipped files count as processed


async def test_a_fence_with_a_blank_info_string_imports(tmp_path: Path) -> None:
    """Issue #430: ```` ``` ```` then blanks failed the whole import with an IndexError."""
    blank = "# Storage\n\n```   \naz storage account list\n```\n\n~~~\t\necho x\n~~~\n"
    world = build_world(tmp_path, {"docs/storage.md": blank.encode(), "docs/ok.md": b"# Ok\n"})

    await world.run(make_job(), world.progress)

    articles = {a.path: a for a in world.catalog.stored[0].articles}
    assert sorted(articles) == ["docs/ok.md", "docs/storage.md"]
    assert [c.code_languages for c in articles["docs/storage.md"].chunks] == [()]
    assert world.progress.problems == []


async def test_a_file_the_chunker_cannot_cut_is_skipped_and_the_rest_imported(
    tmp_path: Path,
) -> None:
    world = build_world(
        tmp_path,
        {
            "docs/auth.md": AUTH.encode(),
            "docs/bad.md": b"# Bad\n\nCuts badly.\n",
            "docs/install.md": INSTALL.encode(),
        },
    )
    world.chunker.failing = {"docs/bad.md"}

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/auth.md", "docs/install.md"]
    assert world.progress.problems == [
        ("docs/bad.md", ProblemCode.UNPARSABLE, "could not be parsed or chunked: IndexError")
    ]
    assert ProblemCode.UNPARSABLE.is_skip
    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]
    assert world.progress.reports[-1] == (3, 3)  # the failed file counts as processed


async def test_every_path_of_a_blob_the_chunker_cannot_cut_is_listed(tmp_path: Path) -> None:
    bad = b"# Bad\n"  # one blob at two paths: chunked once, listed twice
    world = build_world(
        tmp_path, {"docs/a.md": bad, "docs/b.md": bad, "docs/install.md": INSTALL.encode()}
    )
    world.chunker.failing = {"docs/a.md"}

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/install.md"]
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/a.md", ProblemCode.UNPARSABLE),
        ("docs/b.md", ProblemCode.UNPARSABLE),
    ]


async def test_a_file_that_cannot_be_parsed_is_skipped_and_the_rest_imported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = parsing_code.parse_article

    def parse(path: str, text: str) -> ParsedArticle:
        if path == "docs/bad.md":
            raise RecursionError
        return real(path, text)

    monkeypatch.setattr(parsing_code, "parse_article", parse)
    world = build_world(tmp_path, {"docs/bad.md": b"# Bad\n", "docs/install.md": INSTALL.encode()})

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/install.md"]
    assert world.progress.problems == [
        ("docs/bad.md", ProblemCode.UNPARSABLE, "could not be parsed or chunked: RecursionError")
    ]
    assert world.chunker.chunked == ["docs/install.md"]


async def test_no_file_is_parsed_on_the_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop, parsed_on = threading.get_ident(), list[int]()
    real = MarkdownIt.parse

    def parse(self: MarkdownIt, src: str, env: EnvType | None = None) -> list[Token]:
        parsed_on.append(threading.get_ident())
        return real(self, src, env)

    monkeypatch.setattr(MarkdownIt, "parse", parse)
    files = {
        "README.md": b"# Acme\n",
        "docs/broken.md": b"---\ntitle: [\n---\n# Broken\n\n![a](a.png)\n",  # rebuilt by a parse
        "docs/includes.md": b"# A\n\n[!INCLUDE [b](b.md)]\n\n{!c.md!}\n",
        "docs/other.rst": b"Other\n=====\n\n.. image:: a.png\n",
    }

    def world(folder: str, stored: Stored | None) -> World:
        (tmp_path / folder).mkdir()
        converters, includes = (RestructuredTextConverter(),), DocfxIncludes()
        return build_world(
            tmp_path / folder, files, stored=stored, converters=converters, includes=includes
        )

    first = world("first", None)
    await first.run(make_job(), first.progress)
    again = world("again", Stored().keep(first.catalog.stored[0]))
    await again.run(make_job(), again.progress)

    assert again.progress.parses[-1] == (1, 2)  # the Markdown files were taken as stored
    assert parsed_on
    assert loop not in parsed_on


async def test_a_file_over_the_time_limit_is_listed_and_the_rest_imported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = itertools.count()  # a second passes at every look: long files run out of time
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: next(clock))
    long = b"Title\n=====\n\n" + b"Some *text*.\n\n" * MAX_FILE_SECONDS
    files = {
        "README.md": long,
        "docs/install.md": INSTALL.encode(),
        "docs/long.adoc": long,
        "docs/long.md": long,
        "docs/long.rst": long,
        "docs/long_includes.md": b"[!INCLUDE [b](b.md)]\n\n" + long,
        "docs/long.sgml": b"<chapter><title>Long</title>%s</chapter>"
        % (b"<sect1><title>S</title></sect1>" * MAX_FILE_SECONDS),
        "docs/short.rst": b"Short\n=====\n",
    }
    converters = (RestructuredTextConverter(), AsciiDocConverter())
    world = build_world(
        tmp_path,
        files,
        converters=converters,
        includes=DocfxIncludes(),
        indexers=(DocBookIndexer(),),
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == [
        "docs/install.md",
        "docs/short.rst",
    ]
    reason = f"took longer than {MAX_FILE_SECONDS} seconds to parse or chunk"
    assert sorted(world.progress.problems) == [
        (path, ProblemCode.UNPARSABLE, reason) for path in sorted(files) if "long" in path
    ]


async def test_converting_a_file_and_parsing_the_result_each_have_their_own_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock, most = [0.0], MAX_FILE_SECONDS * 0.6
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: clock[0])
    convert, article = RestructuredTextConverter.convert, reading_code.converted_article

    def slow_convert(
        self: RestructuredTextConverter, path: str, source: str, files: IncludedFiles
    ) -> ConvertedArticle:
        clock[0] += most
        return convert(self, path, source, files)

    def slow_article(path: str, converted: ConvertedArticle) -> ParsedArticle:
        clock[0] += most if "long" not in path else MAX_FILE_SECONDS + 1
        return article(path, converted)

    monkeypatch.setattr(RestructuredTextConverter, "convert", slow_convert)
    monkeypatch.setattr(reading_code, "converted_article", slow_article)
    files = {"docs/a.rst": b"A\n=\n", "docs/long.rst": b"Long\n====\n"}
    world = build_world(tmp_path, files, converters=(RestructuredTextConverter(),))

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/a.rst"]
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/long.rst", ProblemCode.UNPARSABLE)
    ]


async def test_an_article_that_takes_too_long_to_chunk_is_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"docs/install.md": INSTALL.encode(), "docs/long.md": b"# A\n" * MAX_FILE_SECONDS}
    world = build_world(tmp_path, files)
    clock, cut = itertools.count(), world.chunker.chunked  # time passes in the chunker only
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: next(clock) if cut else 0)

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/install.md"]
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/long.md", ProblemCode.UNPARSABLE)
    ]


async def test_when_no_file_can_be_cut_the_import_has_no_articles(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/bad.md": b"# Bad\n"})
    world.chunker.failing = {"docs/bad.md"}

    with pytest.raises(NoArticlesError):
        await world.run(make_job(), world.progress)

    assert world.log == []
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/bad.md", ProblemCode.UNPARSABLE)
    ]


async def test_running_out_of_memory_while_chunking_still_fails_the_import(
    tmp_path: Path,
) -> None:
    world = build_world(tmp_path, {"docs/bad.md": b"# Bad\n", "docs/ok.md": INSTALL.encode()})
    world.chunker.failing, world.chunker.error = {"docs/bad.md"}, MemoryError()

    with pytest.raises(MemoryError):  # not about one file: the whole import stops
        await world.run(make_job(), world.progress)

    assert world.log == []
    assert world.progress.problems == []


async def test_a_file_name_that_is_not_utf8_is_skipped_with_a_printable_path(
    tmp_path: Path,
) -> None:
    odd = os.fsdecode(b"docs/caf\xe9.md")
    try:
        (tmp_path / os.fsdecode(b"caf\xe9.md")).touch()
    except OSError as error:
        if error.errno != errno.EILSEQ:
            raise
        pytest.skip("this filesystem refuses file names that are not UTF-8 (EILSEQ)")
    world = build_world(tmp_path, {odd: INSTALL.encode(), "docs/ok.md": INSTALL.encode()})

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/ok.md"]
    ((path, code, _),) = world.progress.problems
    assert code == ProblemCode.BAD_FILE_NAME
    assert path.isprintable()
    path.encode()  # would raise on a lone surrogate


async def test_paths_the_checkout_left_out_are_listed_as_problems_not_dropped(
    tmp_path: Path,
) -> None:
    """#773: twins a case-insensitive disk cannot hold apart are named, never silently lost."""
    world = build_world(tmp_path, {"docs/ok.md": INSTALL.encode()})
    world.gateway.left = ("docs/Guide.md", "docs/guide.md", "src/Main.py", "src/main.py")

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/ok.md"]
    reason = (
        "its path differs from another file's only in letter case (in its name or a folder's), "
        "which this server's disk cannot keep apart"
    )
    assert world.progress.problems == [
        ("docs/Guide.md", ProblemCode.UNREADABLE, reason),
        ("docs/guide.md", ProblemCode.UNREADABLE, reason),
    ]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
async def test_a_file_that_cannot_be_opened_is_skipped_not_fatal(tmp_path: Path) -> None:
    def lock(folder: Path) -> None:
        (folder / "docs/locked.md").chmod(0)

    world = build_world(
        tmp_path,
        {"docs/ok.md": INSTALL.encode(), "docs/locked.md": INSTALL.encode()},
        after_write=lock,
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/ok.md"]
    assert world.progress.problems == [("docs/locked.md", ProblemCode.UNREADABLE, "unreadable")]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
async def test_a_folder_that_cannot_be_listed_fails_the_import_before_anything_is_stored(
    tmp_path: Path,
) -> None:
    def lock(folder: Path) -> None:
        (folder / "docs/secret").chmod(0)

    world = build_world(
        tmp_path,
        {"docs/ok.md": INSTALL.encode(), "docs/secret/a.md": INSTALL.encode()},
        after_write=lock,
    )

    try:
        with pytest.raises(CheckoutUnreadableError):
            await world.run(make_job(), world.progress)
    finally:
        (tmp_path / "checkout/docs/secret").chmod(0o700)

    assert world.log == []


async def test_a_fetch_that_fails_on_the_disk_is_not_an_unreadable_checkout(
    tmp_path: Path,
) -> None:
    """A full disk while fetching is the machine's state, not the commit's: not permanent."""
    world = build_world(tmp_path, {"docs/ok.md": INSTALL.encode()})
    world.gateway.error = OSError(errno.ENOSPC, "No space left on device")

    with pytest.raises(OSError, match="No space left") as raised:
        await world.run(make_job(), world.progress)

    assert not isinstance(raised.value, CheckoutUnreadableError)
    assert world.log == []


async def test_a_file_over_the_cap_is_not_opened(tmp_path: Path, monkeypatch) -> None:
    world = build_world(
        tmp_path, {"docs/ok.md": INSTALL.encode(), "docs/big.md": b"x" * 100}, max_bytes=50
    )
    opened: list[str] = []
    real_open = os.open

    def recording_open(path, *args, **kwargs):
        opened.append(str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", recording_open)

    await world.run(make_job(), world.progress)

    assert [Path(p).name for p in opened] == ["ok.md"]


async def test_an_import_over_the_byte_budget_fails_before_anything_is_stored(
    tmp_path: Path,
) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.md": b"a" * 60, "docs/b.md": b"b" * 60},
        max_import_bytes=100,
    )

    with pytest.raises(ImportTooLargeError):
        await world.run(make_job(), world.progress)

    assert world.log == []


async def test_a_job_without_a_pinned_commit_is_refused(world: World) -> None:
    with pytest.raises(ImportNotPinnedError):
        await world.run(make_job(commit=None), world.progress)
    with pytest.raises(ImportNotPinnedError):
        await world.run(make_job(version=None), world.progress)


async def test_the_kind_comes_from_the_job_and_a_branch_is_fetched_by_its_ref(
    world: World,
) -> None:
    await world.run(make_job(version="main", kind=RefKind.BRANCH), world.progress)

    assert world.catalog.stored[0].kind is RefKind.BRANCH
    assert world.gateway.fetched == [(SHA, "", ["refs/heads/main"])]


async def test_a_pinned_commit_is_fetched_by_sha_alone(world: World) -> None:
    await world.run(make_job(version=SHA, kind=RefKind.COMMIT), world.progress)

    assert world.catalog.stored[0].kind is RefKind.COMMIT
    assert world.gateway.fetched == [(SHA, "", [])]


class CountingJobs:
    def __init__(self) -> None:
        self.saves = 0

    async def save(self, job: Job) -> None:
        del job
        self.saves += 1


async def test_progress_is_stored_now_and_then_not_for_every_file() -> None:
    jobs = CountingJobs()
    progress = vars(progress_code)["Progress"](jobs=jobs, job=make_job())

    await progress.report(done=0, total=1000)
    for done in range(1, 1001):
        await progress.report(done=done, total=1000)
        await progress.problem(f"docs/{done}.md", ProblemCode.BINARY, "skipped")

    assert jobs.saves < 30
    assert (progress.job.done, progress.job.total) == (1000, 1000)
    assert len(progress.job.problems) == MAX_JOB_PROBLEMS  # the cap holds for exactly 1000


def test_a_job_lists_a_bounded_number_of_skipped_files() -> None:
    job = make_job()
    for i in range(MAX_JOB_PROBLEMS + 50):
        job = job.with_problem(f"docs/{i}.md", ProblemCode.BINARY, "skipped")

    assert len(job.problems) == MAX_JOB_PROBLEMS + 1
    assert not job.problems[-1].path
    assert job.problems[-1].code == ProblemCode.TRUNCATED
    assert job.problems[-1].reason.startswith("50 more")
    assert job.skipped_count == MAX_JOB_PROBLEMS + 50


@pytest.mark.parametrize("note", [ProblemCode.FRONT_MATTER, ProblemCode.MARKUP])
def test_notes_are_capped_apart_and_never_crowd_out_skips(note: ProblemCode) -> None:
    job = make_job()
    for i in range(MAX_JOB_NOTES + 30):
        job = job.with_problem(f"n/{i}.md", note, "note")
    for i in range(MAX_JOB_PROBLEMS + 5):
        job = job.with_problem(f"docs/{i}.md", ProblemCode.BINARY, "skipped")
    job = job.with_problem("late.md", note, "ignored")  # notes are full

    assert job.notes == MAX_JOB_NOTES
    assert job.skipped_count == MAX_JOB_PROBLEMS + 5
    assert len(job.problems) == MAX_JOB_NOTES + MAX_JOB_PROBLEMS + 1


async def test_front_matter_problems_are_listed_per_file_and_the_article_is_imported(
    tmp_path: Path,
) -> None:
    broken = "---\ntitle: [unclosed\n---\n# Install\n\nbody\n"
    world = build_world(
        tmp_path, {"docs/broken.md": broken.encode(), "docs/ok.md": INSTALL.encode()}
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/broken.md", "docs/ok.md"]
    ((path, code, reason),) = world.progress.problems
    assert (path, code) == ("docs/broken.md", ProblemCode.FRONT_MATTER)
    assert reason.startswith("malformed front matter")


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"plain", "plain"),
        (b"\xef\xbb\xbfhi", "hi"),  # UTF-8 BOM stripped
        (b"caf\xe9", "caf\xe9"),  # Latin-1 via Windows-1252
        ("h\xe9".encode("utf-16"), "h\xe9"),
        (codecs.BOM_UTF16_BE + "h\xe9".encode("utf-16-be"), "h\xe9"),
        ("h\xe9".encode("utf-32"), "h\xe9"),
        (b"a\0b", ProblemCode.BINARY),
        (b"\xef\xbb\xbfa\0b", ProblemCode.BINARY),  # a UTF-8 BOM does not excuse NULs
        (b"caf\x81", ProblemCode.UNDECODABLE),  # undefined in Windows-1252
        (b"\xff\xfeh", ProblemCode.UNDECODABLE),  # BOM, odd length: no mojibake fallback
        (b"\xff\xfe\x00\xd8", ProblemCode.UNDECODABLE),  # lone surrogate
        (b"\x01\x02\x03\x04\x05abc\xe9", ProblemCode.UNDECODABLE),  # control characters
    ],
)
def test_decode(data: bytes, expected: str | ProblemCode) -> None:
    result = decode_text(data)
    if isinstance(expected, ProblemCode):
        assert isinstance(result, Skip)
        assert result.code == expected
    else:
        assert result == expected


async def test_a_readme_that_is_a_symlink_is_absent(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.md": INSTALL.encode(), "secret.md": README},
        links={"README.md": "secret.md"},
    )

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", None, None)]


async def test_a_readme_that_is_not_a_plain_file_is_absent(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode()})
    world.gateway.after_write = lambda folder: os.mkfifo(folder / "README.md")

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", None, None)]


async def test_a_summary_that_blows_up_does_not_fail_the_import(tmp_path: Path) -> None:
    files = {"docs/a.md": INSTALL.encode(), "README.md": README}
    world = build_world(tmp_path, files, readme=Exploding())

    await world.run(make_job(), world.progress)

    assert world.catalog.described == [("/a/b", "v1", None, None)]
    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]


async def test_a_library_removed_before_the_import_runs_fails_the_job_cleanly(
    world: World,
) -> None:
    jobs = InMemoryJobRepository.of([make_job()])
    importer = replace(world.run, sources=InMemoryLibrarySources())
    run_next = RunNextJobUseCase(
        jobs=jobs, clock=SystemClock(), handlers={JobKind.IMPORT: importer}
    )

    assert await run_next()

    job = await jobs.get(JobId("j1"))
    assert job is not None
    assert job.state is JobState.FAILED
    assert job.error is not None
    assert "/a/b" in job.error
    assert world.log == []  # nothing stored
    assert world.gateway.fetched == []


async def test_two_new_files_with_the_same_content_are_one_chunk_set(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode(), "docs/b.md": INSTALL.encode()})

    await world.run(make_job(), world.progress)

    assert world.progress.counts == [(1, 0)]  # one chunk set cut, none reused


OLD = "b" * 40
V13 = ImportedRef(ref="v1.3.0", kind=RefKind.TAG, commit_sha=OLD)


@dataclass(slots=True)
class FakeRenames:
    """A ``RenameSource`` that answers with ``found`` (or raises ``error``) and notes the asks."""

    found: Sequence[GitRename] = ()
    error: BaseException | None = None
    asked: list[tuple[str, str, list[str]]] = field(default_factory=list)

    async def renames(
        self,
        repository: RepositoryUrl,
        old_sha: str,
        new_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[GitRename]:
        del repository, credential
        self.asked.append((old_sha, new_sha, list(refs)))
        if self.error:
            raise self.error
        return self.found


def moved(old: str, new: str, similarity: int = 100) -> GitRename:
    return GitRename(old_path=old, new_path=new, similarity=similarity)


async def test_renames_since_the_previous_version_are_stored_with_the_new_one(
    tmp_path: Path,
) -> None:
    source = FakeRenames([moved("docs/setup.md", "docs/install.md", 84)])
    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=source, imported=[V13]
    )

    await world.run(make_job("v1.4.0"), world.progress)

    (version,) = world.catalog.stored
    assert version.renamed_from == "v1.3.0"
    assert version.renames == (moved("docs/setup.md", "docs/install.md", 84),)
    assert source.asked == [(OLD, SHA, ["refs/tags/v1.4.0", "refs/tags/v1.3.0"])]


async def test_a_version_where_nothing_moved_still_names_the_version_it_follows(
    tmp_path: Path,
) -> None:
    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=FakeRenames(), imported=[V13]
    )

    await world.run(make_job("v1.4.0"), world.progress)

    (version,) = world.catalog.stored
    # The link lets a path be followed across this version to newer ones (#201).
    assert (version.renamed_from, version.renames) == ("v1.3.0", ())


async def test_only_renames_into_imported_articles_from_selected_paths_are_kept(
    tmp_path: Path,
) -> None:
    source = FakeRenames(
        [
            moved("docs/a.md", "docs/install.md"),
            moved("docs/a.md", "docs/gone.md"),  # not an article of the new version
            moved("other/b.md", "docs/install.md"),  # came from outside the library's paths
            moved("docs/same.md", "docs/same.md"),
            moved("docs/bad\udcff.md", "docs/install.md"),  # a stray byte in git's path
        ]
    )
    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=source, imported=[V13]
    )

    await world.run(make_job("v1.4.0"), world.progress)

    assert world.catalog.stored[0].renames == (moved("docs/a.md", "docs/install.md"),)


async def test_a_resync_of_a_branch_chains_its_earlier_renames_with_the_new_ones(
    tmp_path: Path,
) -> None:
    source = FakeRenames([moved("docs/b.md", "docs/install.md", 90)])
    before = ImportedRef(ref="main", kind=RefKind.BRANCH, commit_sha=OLD)
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=source,
        imported=[V13, before],
        earlier=[moved("docs/a.md", "docs/b.md", 70), moved("docs/x.md", "docs/gone.md")],
        kind=JobKind.REFRESH,
    )

    await world.run(make_job("main", kind=RefKind.BRANCH), world.progress)

    (version,) = world.catalog.stored
    assert version.renamed_from == "main"
    assert version.renames == (
        moved("docs/a.md", "docs/install.md", 70),  # chained, the lower similarity
        moved("docs/b.md", "docs/install.md", 90),
    )  # x.md -> gone.md is dropped: its target is not an article any more
    assert source.asked[0][:2] == (OLD, SHA)


async def test_a_branch_synced_to_the_same_commit_keeps_its_map(tmp_path: Path) -> None:
    source = FakeRenames()
    same = ImportedRef(ref="main", kind=RefKind.BRANCH, commit_sha=SHA)
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=source,
        imported=[same],
        earlier=[moved("docs/a.md", "docs/install.md")],
        kind=JobKind.REFRESH,
    )

    await world.run(make_job("main", kind=RefKind.BRANCH), world.progress)

    assert world.catalog.stored[0].renames == (moved("docs/a.md", "docs/install.md"),)
    assert source.asked == []


async def test_a_failing_branch_sync_keeps_the_earlier_map(tmp_path: Path) -> None:
    before = ImportedRef(ref="main", kind=RefKind.BRANCH, commit_sha=OLD)
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames(error=RepositoryUnreachableError("it took too long")),
        imported=[before],
        earlier=[moved("docs/a.md", "docs/install.md")],
        kind=JobKind.REFRESH,
    )

    await world.run(make_job("main", kind=RefKind.BRANCH), world.progress)

    assert world.catalog.stored[0].renames == (moved("docs/a.md", "docs/install.md"),)


async def test_a_resync_of_a_tag_gives_the_same_map_as_its_first_import(tmp_path: Path) -> None:
    source = FakeRenames([moved("docs/setup.md", "docs/install.md", 84)])
    again = ImportedRef(ref="v1.4.0", kind=RefKind.TAG, commit_sha=OLD)
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=source,
        imported=[V13, again],
        kind=JobKind.REFRESH,
    )

    await world.run(make_job("v1.4.0"), world.progress)

    (version,) = world.catalog.stored
    assert (version.renamed_from, version.renames) == (
        "v1.3.0",
        (moved("docs/setup.md", "docs/install.md", 84),),
    )
    assert source.asked[0][0] == V13.commit_sha  # never compared with itself


@pytest.mark.parametrize(
    ("version", "imported", "kind"),
    [
        ("v1.4.0", [], RefKind.TAG),  # the first version has nothing to compare with
        ("main", [V13], RefKind.BRANCH),  # a branch has no place in a version order
        ("v1.4.0", [ImportedRef(ref="v1.4.0", kind=RefKind.TAG, commit_sha=SHA)], RefKind.TAG),
        ("main", [], RefKind.BRANCH),  # a branch never imported has no earlier commit
        # A tag without an order, re-imported after it moved, is never its own past (#82).
        ("stable", [ImportedRef(ref="stable", kind=RefKind.TAG, commit_sha=OLD)], RefKind.TAG),
    ],
)
async def test_without_a_previous_version_git_is_not_asked(
    tmp_path: Path, version: str, imported: list[ImportedRef], kind: RefKind
) -> None:
    source = FakeRenames([moved("docs/a.md", "docs/install.md")])
    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=source, imported=imported
    )

    await world.run(make_job(version, kind=kind), world.progress)

    assert source.asked == []
    assert (world.catalog.stored[0].renamed_from, world.catalog.stored[0].renames) == (None, ())


@pytest.mark.parametrize(
    "error",
    [RepositoryUnreachableError("it took too long"), RuntimeError("git exploded"), OSError("disk")],
)
async def test_a_failing_rename_detection_never_fails_the_import(
    tmp_path: Path, error: Exception
) -> None:
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames(error=error),
        imported=[V13],
    )

    await world.run(make_job("v1.4.0"), world.progress)

    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]
    assert (world.catalog.stored[0].renamed_from, world.catalog.stored[0].renames) == (None, ())


async def test_cancelling_the_import_is_not_swallowed_by_rename_detection(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames(error=asyncio.CancelledError()),
        imported=[V13],
    )

    with pytest.raises(asyncio.CancelledError):
        await world.run(make_job("v1.4.0"), world.progress)

    assert world.catalog.stored == []


NEW = "c" * 40
V14 = ImportedRef(ref="v1.4.0", kind=RefKind.TAG, commit_sha=NEW)


async def test_an_older_version_imported_later_renews_the_map_of_the_next_newer_one(
    tmp_path: Path,
) -> None:
    source = FakeRenames(
        [
            moved("docs/setup.md", "docs/install.md", 84),
            moved("docs/same.md", "docs/same.md"),
            moved("other/b.md", "docs/b.md"),  # came from outside the library's paths
        ]
    )
    world = build_world(
        tmp_path, {"docs/setup.md": INSTALL.encode()}, renames=source, imported=[V14]
    )
    world.catalog.manual_tags = {"docs/install.md": ("legacy",)}

    await world.run(make_job("v1.3.0"), world.progress)

    (version,) = world.catalog.stored
    assert (version.renamed_from, version.renames) == (None, ())  # v1.3.0 is the oldest
    assert source.asked == [(SHA, NEW, ["refs/tags/v1.4.0", "refs/tags/v1.3.0"])]
    assert world.catalog.replaced == [
        ("v1.4.0", "v1.3.0", (moved("docs/setup.md", "docs/install.md", 84),))
    ]
    assert world.log[-4:] == [
        "catalog replace_renames v1.4.0",
        "chunks retag active v1.4.0 ['docs/install.md']",
        "chunks retag later ['docs/install.md']",
        "catalog describe",
    ]


async def test_a_resume_after_publishing_renews_the_newer_map_without_publishing_again(
    tmp_path: Path,
) -> None:
    """The renewal is no durable step: a run killed in it does it again, and only it."""
    source = FakeRenames([moved("docs/setup.md", "docs/install.md", 84)])
    world = build_world(
        tmp_path, {"docs/setup.md": INSTALL.encode()}, renames=source, imported=[V14]
    )
    checkpoints = InMemoryCheckpoints()
    world.run = replace(world.run, checkpoints=checkpoints)
    world.catalog.fail_at = "replace_renames v1.4.0"  # caught; the import goes on
    await world.run(make_job("v1.3.0"), world.progress)
    world.catalog.fail_at = None

    resumed = checkpoints.resumed()
    world.run = replace(world.run, checkpoints=resumed)
    await world.run(make_job("v1.3.0"), world.progress)

    assert resumed.ran == []  # every step replayed: nothing fetched, stored or activated again
    assert len(world.catalog.stored) == 1
    assert world.catalog.replaced == [
        ("v1.4.0", "v1.3.0", (moved("docs/setup.md", "docs/install.md", 84),))
    ]


async def test_only_the_version_whose_previous_one_this_is_now_is_renewed(
    tmp_path: Path,
) -> None:
    source = FakeRenames([moved("docs/a.md", "docs/install.md")])
    v12 = ImportedRef(ref="v1.2.0", kind=RefKind.TAG, commit_sha=OLD)
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=source,
        imported=[v12, V14, ImportedRef(ref="main", kind=RefKind.BRANCH, commit_sha=NEW)],
    )

    await world.run(make_job("v1.3.0"), world.progress)

    assert [r[:2] for r in world.catalog.replaced] == [("v1.4.0", "v1.3.0")]
    assert [asked[:2] for asked in source.asked] == [(OLD, SHA), (SHA, NEW)]


@pytest.mark.parametrize("kind", [RefKind.BRANCH, RefKind.COMMIT])
async def test_a_version_out_of_the_tag_order_renews_nothing(tmp_path: Path, kind: RefKind) -> None:
    source = FakeRenames([moved("docs/a.md", "docs/install.md")])
    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=source, imported=[V14]
    )

    await world.run(make_job("v1.3.0", kind=kind), world.progress)

    assert source.asked == []
    assert world.catalog.replaced == []


async def test_a_newer_map_git_cannot_give_is_left_as_it_was(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames(error=RepositoryUnreachableError("it took too long")),
        imported=[V14],
    )

    await world.run(make_job("v1.3.0"), world.progress)

    assert world.catalog.replaced == []
    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]


@pytest.mark.parametrize("failing", ["replace_renames v1.4.0", "retag active v1.4.0"])
async def test_a_failing_renewal_never_fails_the_import_of_the_older_version(
    tmp_path: Path, failing: str
) -> None:
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames([moved("docs/a.md", "docs/install.md")]),
        imported=[V14],
    )
    world.catalog.manual_tags = {"docs/install.md": ("legacy",)}
    side = world.catalog if failing.startswith("replace") else world.chunks
    side.fail_at = failing if side is world.catalog else f"{failing} ['docs/install.md']"

    await world.run(make_job("v1.3.0"), world.progress)

    assert world.log[-1] == "catalog describe"
    assert "catalog discard m1 /a/b" not in world.log


async def test_a_newer_version_removed_meanwhile_is_not_retagged(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/install.md": INSTALL.encode()},
        renames=FakeRenames([moved("docs/a.md", "docs/install.md")]),
        imported=[V14],
    )
    world.catalog.serving = False

    await world.run(make_job("v1.3.0"), world.progress)

    assert world.log[-2:] == ["catalog replace_renames v1.4.0", "catalog describe"]


async def test_renames_are_not_asked_for_while_a_fetch_slot_is_held(tmp_path: Path) -> None:
    held: list[bool] = []

    class Probe(FakeRenames):
        async def renames(self, *args: object, **kwargs: object) -> Sequence[GitRename]:
            del args, kwargs
            held.append(world.gateway.open)
            return []

    world = build_world(
        tmp_path, {"docs/install.md": INSTALL.encode()}, renames=Probe(), imported=[V13]
    )

    await world.run(make_job("v1.4.0"), world.progress)

    assert held == [False]  # two imports each holding a slot and waiting for a second could stall


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>'
PAGE = b"# Flow\n\n![flow](../img/flow.png) ![again](../img/flow.png) ![logo](logo.svg)\n"


async def test_referenced_images_are_imported_from_both_checkouts(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/guide/flow.md": PAGE, "docs/guide/logo.svg": SVG},
        elsewhere={"docs/img/flow.png": PNG},
    )

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert [(i.path, i.content_type, i.blob_sha, i.data) for i in version.images] == [
        ("docs/guide/logo.svg", "image/svg+xml", git_blob_sha(SVG), SVG),
        ("docs/img/flow.png", "image/png", git_blob_sha(PNG), PNG),
    ]
    assert world.gateway.extra == [(["docs/img/flow.png"], 2**30 - len(SVG) + 2**20)]
    assert world.progress.problems == []


async def test_each_image_is_kept_by_the_one_step_that_read_it(tmp_path: Path) -> None:
    """A step's result is stored: an image in two of them would be stored twice."""
    world = build_world(
        tmp_path,
        {"docs/guide/flow.md": PAGE, "docs/guide/logo.svg": SVG},
        elsewhere={"docs/img/flow.png": PNG},
    )
    checkpoints = InMemoryCheckpoints()
    world.run = replace(world.run, checkpoints=checkpoints)

    await world.run(make_job(), world.progress)

    results = dict(checkpoints.completed)
    assets = results["read the README, context7.json and the images"]
    outside = results["fetch the images outside the selection"]
    assert isinstance(assets, tuple)
    inside = assets[2]
    assert isinstance(inside, ImageBudget)
    assert isinstance(outside, ImageBudget)
    assert [i.path for i in inside.images] == ["docs/guide/logo.svg"]
    assert [i.path for i in outside.images] == ["docs/img/flow.png"]
    assert [i.path for i in world.catalog.stored[0].images] == [
        "docs/guide/logo.svg",
        "docs/img/flow.png",
    ]


async def test_no_second_fetch_when_the_first_checkout_has_every_image(tmp_path: Path) -> None:
    world = build_world(tmp_path, {"docs/a.md": b"![](x.png)", "docs/x.png": PNG})

    await world.run(make_job(), world.progress)

    assert world.gateway.extra == []
    assert [i.path for i in world.catalog.stored[0].images] == ["docs/x.png"]


async def test_unsafe_and_unusable_images_are_skipped_and_listed(tmp_path: Path) -> None:
    page = (
        b"![a](fake.png) ![b](big.png) ![c](missing.png) ![d](https://x.test/e.png)"
        b" ![e](../../../../etc/passwd.png) ![f](text.svg) ![g](xxe.svg) ![h](ok.png)"
    )
    world = build_world(
        tmp_path,
        {
            "docs/a.md": page,
            "docs/fake.png": b"<html><script>alert(1)</script></html>",
            "docs/big.png": PNG + b"x" * 100,
            "docs/text.svg": b"just text",
            "docs/xxe.svg": b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="x"/>',
            "docs/ok.png": PNG,
        },
        max_image_bytes=64,
    )

    await world.run(make_job(), world.progress)

    assert [i.path for i in world.catalog.stored[0].images] == ["docs/ok.png"]
    assert sorted((p, c) for p, c, _ in world.progress.problems) == [
        ("docs/big.png", "too_large"),
        ("docs/fake.png", "not_an_image"),
        ("docs/missing.png", "missing_image"),
        ("docs/text.svg", "not_an_image"),
        ("docs/xxe.svg", "not_an_image"),
    ]


async def test_the_version_keeps_images_up_to_its_budget_and_skips_the_rest(
    tmp_path: Path,
) -> None:
    files = {"docs/a.md": b"![](a.png) ![](b.png) ![](c.png)"} | {
        f"docs/{n}.png": PNG + n.encode() for n in "abc"
    }
    world = build_world(tmp_path, files, max_images_bytes=2 * (len(PNG) + 1))

    await world.run(make_job(), world.progress)

    assert [i.path for i in world.catalog.stored[0].images] == ["docs/a.png", "docs/b.png"]
    assert [(p, c) for p, c, _ in world.progress.problems] == [("docs/c.png", "image_budget")]


async def test_outside_images_too_big_for_the_budget_are_skipped_not_fatal(
    tmp_path: Path,
) -> None:
    """Entra: thousands of referenced images outside the selection must not fail the import."""
    names = [f"docs/media/{n:03}.png" for n in range(120)]
    page = " ".join(f"![]({n.removeprefix('docs/')})" for n in ["docs/media/huge.png", *names])
    huge = PNG + b"h" * 5000
    world = build_world(
        tmp_path,
        {"docs/a.md": page.encode()},
        elsewhere=dict.fromkeys(names, PNG) | {"docs/media/huge.png": huge},
        max_image_bytes=64,
        max_images_bytes=10 * len(PNG),
    )
    world.gateway.bounded = True

    await world.run(make_job(), world.progress)

    assert len(world.catalog.stored[0].images) == 10
    problems = {p: c for p, c, _ in world.progress.problems}
    assert problems["docs/media/huge.png"] == "too_large"
    assert problems["docs/media/010.png"] == "image_budget"
    assert len(world.gateway.extra) > 1  # fetched in batches, the big batch halved
    reasons = {p: r for p, _, r in world.progress.problems}
    assert (
        reasons["docs/media/huge.png"] == "larger than what is left of the version's image budget"
    )


async def test_an_outside_image_over_the_fetch_limit_names_that_setting(tmp_path: Path) -> None:
    """The admin's ``EXACTDOCS_MAX_FETCH_BYTES``, not the image budget, turned it away (#703)."""
    names = [f"docs/media/{n:02}.png" for n in range(5)]
    page = " ".join(f"![]({n.removeprefix('docs/')})" for n in [*names, "docs/media/big.png"])
    world = build_world(
        tmp_path,
        {"docs/a.md": page.encode()},
        elsewhere=dict.fromkeys(names, PNG) | {"docs/media/big.png": PNG + b"b" * 500},
    )
    world.gateway.bounded = True
    world.gateway.fetch_limit = 200  # far below the image budget

    await world.run(make_job(), world.progress)

    assert [i.path for i in world.catalog.stored[0].images] == names
    [(path, code, reason)] = world.progress.problems
    assert (path, code) == ("docs/media/big.png", "too_large")
    assert reason == "over the fetch limit EXACTDOCS_MAX_FETCH_BYTES"  # no promise (#703)
    assert world.gateway.extra.count(([], 0)) == 1  # no file fits: halved, asked once (#717)


async def test_outside_images_stop_when_the_fetch_limit_trips_before_any_image(
    tmp_path: Path,
) -> None:
    """The setting trips before any image: no halving down to single images (#717)."""
    names = [f"docs/media/{n:03}.png" for n in range(120)]  # three batches
    pages = {
        f"docs/{a}.md": " ".join(f"![]({n.removeprefix('docs/')})" for n in part).encode()
        for a, part in (("a", names[:60]), ("b", names[60:]))  # at most 100 per article
    }
    world = build_world(tmp_path, pages, elsewhere=dict.fromkeys(names, PNG))
    world.gateway.bounded = True
    world.gateway.fetch_limit = 200
    world.gateway.tree_bytes = 1000  # every fetch of the commit, even of no file, is too big

    await world.run(make_job(), world.progress)

    assert world.catalog.stored[0].images == ()
    assert len(world.gateway.extra) == 2  # the first batch, then one fetch of no file
    reason = "over the fetch limit EXACTDOCS_MAX_FETCH_BYTES"
    assert world.progress.problems == [(n, "too_large", reason) for n in names]


async def test_a_files_budget_error_on_the_fetch_of_no_file_still_halves(tmp_path: Path) -> None:
    """Only a setting tripped without a file skips the rest; the step does not fail (#717)."""
    names = [f"docs/media/{n:02}.png" for n in range(5)]
    page = " ".join(f"![]({n.removeprefix('docs/')})" for n in [*names, "docs/media/big.png"])
    world = build_world(
        tmp_path,
        {"docs/a.md": page.encode()},
        elsewhere=dict.fromkeys(names, PNG) | {"docs/media/big.png": PNG + b"b" * 500},
    )
    world.gateway.bounded = True
    world.gateway.fetch_limit = 200
    world.gateway.no_file_error = FilesOverBudgetError(0)

    await world.run(make_job(), world.progress)

    assert [i.path for i in world.catalog.stored[0].images] == names
    [(path, code, _)] = world.progress.problems
    assert (path, code) == ("docs/media/big.png", "too_large")
    assert world.gateway.extra.count(([], 0)) == 1


async def test_a_symlinked_image_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "secret.png"
    outside.write_bytes(PNG)
    world = build_world(tmp_path, {"docs/a.md": b"![](l.png)"}, links={"docs/l.png": str(outside)})

    await world.run(make_job(), world.progress)

    assert world.catalog.stored[0].images == ()
    assert [(p, c) for p, c, _ in world.progress.problems] == [("docs/l.png", "not_a_file")]


async def test_an_image_behind_a_symlinked_directory_is_not_read(tmp_path: Path) -> None:
    host = tmp_path / "host"
    host.mkdir()
    (host / "secret.png").write_bytes(PNG)
    world = build_world(
        tmp_path,
        {"docs/a.md": b"![](link/secret.png)"},
        links={"docs/link": str(host)},
    )

    await world.run(make_job(), world.progress)

    assert world.catalog.stored[0].images == ()
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/link/secret.png", "not_a_file")
    ]


async def test_an_article_behind_a_symlinked_directory_is_not_imported(tmp_path: Path) -> None:
    host = tmp_path / "host"
    host.mkdir()
    (host / "leak.md").write_text("# Leak")
    world = build_world(tmp_path, {"docs/a.md": b"# A"}, links={"docs/link": str(host)})

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/a.md"]


async def test_images_looked_for_are_capped_per_version(tmp_path: Path) -> None:
    cap = MAX_WANTED_IMAGES
    files = {  # the parser caps one article at 100 images, so spread them over articles
        f"docs/p{k}.md": " ".join(f"![](i{k}_{n}.png)" for n in range(100)).encode()
        for k in range(cap // 100 + 2)
    }
    world = build_world(tmp_path, files)

    await world.run(make_job(), world.progress)

    assert sum(len(paths) for paths, _ in world.gateway.extra) == cap
    assert [c for _, c, _ in world.progress.problems].count("truncated") == 1


INSTALL_V2 = INSTALL + "\n## Upgrade\n\nRun it again.\n"


def _counting_parses(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    parsed: list[str] = []

    def counting(path: str, source: str) -> ParsedArticle:
        parsed.append(path)
        return parse_article(path, source)

    monkeypatch.setattr(parsing_code, "parse_article", counting)
    return parsed


async def _imported(tmp_path: Path, files: Mapping[str, bytes]) -> ImportedVersion:
    first = build_world(tmp_path / "first", files)
    await first.run(make_job(), first.progress)
    return first.catalog.stored[0]


@pytest.fixture
def first(tmp_path: Path) -> Path:
    (tmp_path / "first").mkdir()
    (tmp_path / "second").mkdir()
    return tmp_path


async def test_a_resync_parses_only_the_files_that_changed(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = await _imported(
        first, {"docs/auth.md": AUTH.encode(), "docs/install.md": INSTALL.encode()}
    )
    world = build_world(
        first / "second",
        {"docs/auth.md": AUTH.encode(), "docs/install.md": INSTALL_V2.encode()},
        stored=Stored().keep(before),
    )
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == ["docs/install.md"]
    assert world.progress.parses == [(1, 1)]
    [auth, install] = world.catalog.stored[0].articles
    assert auth == before.articles[0]  # title, tags, front matter, text and chunks
    assert install.content == INSTALL_V2


async def test_an_article_taken_from_the_catalog_gets_the_tags_the_rules_give_now(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = await _imported(first, {"docs/auth.md": AUTH.encode()})
    world = build_world(
        first / "second",
        {"docs/auth.md": AUTH.encode()},
        rules=(TagRule.of("docs/**", "Api"),),
        stored=Stored().keep(before),
    )
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == []
    assert before.articles[0].tags == ("auth",)
    assert world.catalog.stored[0].articles[0].tags == ("api", "auth")


async def test_an_article_taken_from_the_catalog_reports_include_without_reparsing(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = b"# Models\n\n{!.tmp_examples/models_recursive.md!}\n"
    files = {"docs/usage/models.md": text}
    before = await _imported(first, files)
    world = build_world(first / "second", files, stored=Stored().keep(before))
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == []
    assert world.progress.problems == [
        (
            "docs/usage/models.md",
            ProblemCode.MARKUP,
            "unexpanded Markdown include: .tmp_examples/models_recursive.md",
        )
    ]


async def test_a_parser_change_parses_every_file_again(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"docs/auth.md": AUTH.encode(), "docs/install.md": INSTALL.encode()}
    before = await _imported(first, files)
    world = build_world(
        first / "second", files, stored=Stored().keep(before, parser_version=PARSER_VERSION - 1)
    )
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == ["docs/auth.md", "docs/install.md"]
    assert world.progress.parses == [(2, 0)]


async def test_the_same_file_at_another_path_is_parsed(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The title (from the file name) and the image links depend on the path."""
    before = await _imported(first, {"docs/install.md": b"Run it.\n\n![](img/a.png)\n"})
    world = build_world(
        first / "second",
        {"docs/setup/install.md": b"Run it.\n\n![](img/a.png)\n"},
        stored=Stored().keep(before),
    )
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == ["docs/setup/install.md"]


async def test_a_taken_article_brings_its_images_and_notes_as_a_parse_would(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "---\ntitle: [1]\ntags: 7\n---\nRun it.\n\n![](../img/a.png)\n"
    files = {"docs/install.md": text.encode(), "img/a.png": PNG}
    before = await _imported(first, files)
    plain = build_world(first / "second", files)
    await plain.run(make_job(), plain.progress)
    (first / "third").mkdir()
    world = build_world(first / "third", files, stored=Stored().keep(before))
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == []
    assert world.catalog.stored[0] == plain.catalog.stored[0]
    assert world.progress.problems == plain.progress.problems != []


async def test_a_file_with_malformed_front_matter_is_taken_with_its_note(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Malformed front matter stays in the text; the blob SHA says the file was that text."""
    text = b"---\ntitle: [unclosed\n---\n# Install\n"
    before = await _imported(first, {"docs/install.md": text})
    world = build_world(first / "second", {"docs/install.md": text}, stored=Stored().keep(before))
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == []
    assert world.catalog.stored[0] == before
    assert [code for _, code, _ in world.progress.problems] == [ProblemCode.FRONT_MATTER]


async def test_a_file_only_a_parse_can_tell_from_malformed_front_matter_is_parsed(
    first: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A front matter that loaded to nothing, then a block YAML refuses: that block is Markdown."""
    text = b"---\n# a comment\n---\n---\ntitle: [unclosed\n---\n# Install\n"
    before = await _imported(first, {"docs/install.md": text})
    world = build_world(first / "second", {"docs/install.md": text}, stored=Stored().keep(before))
    parsed = _counting_parses(monkeypatch)

    await world.run(make_job(), world.progress)

    assert parsed == ["docs/install.md"]
    assert world.progress.problems == []


async def test_stored_articles_are_asked_for_in_batches_not_per_file(tmp_path: Path) -> None:
    files = {f"docs/{i}.md": f"# Doc {i}\n\ntext {i}\n".encode() for i in range(1100)}
    stored = Stored()
    world = build_world(tmp_path, files, stored=stored)
    world.run = replace(world.run, batch_files=len(files))  # one step for every file

    await world.run(make_job(), world.progress)

    assert stored.asked == [500, 500, 100]
    assert world.progress.parses == [(1100, 0)]


# ---------------------------------------------------------------- instruction files (RET-08)

ROOT_NOTES = b"# Agent notes\n\nGuides live in docs/guide/.\n"
GUIDE_NOTES = b"Each guide has one H1.\n"


@dataclass(slots=True)
class Policy:
    """A ``GuidancePolicy`` double: the library's repo guidance, and who asked."""

    keep: bool
    asked: list[str] = field(default_factory=list)

    async def instruction_policy(self, library: str) -> InstructionPolicy:
        self.asked.append(library)
        return InstructionPolicy.KEEP if self.keep else InstructionPolicy.DROP


@dataclass(slots=True)
class Files:
    """A ``RepositoryFiles`` double: what the commit holds by path, and what was asked."""

    held: Mapping[str, FetchedFile]
    asked: list[tuple[list[str], int]] = field(default_factory=list)
    error: Exception | None = None

    async def read_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs=(),
        credential: Credential | None = None,
    ) -> dict[str, FetchedFile]:
        del repository, commit_sha, refs, credential
        self.asked.append((list(paths), max_bytes))
        if self.error is not None:
            raise self.error
        return {p: self.held[p] for p in paths if p in self.held}


def _held(**extra: FetchedFile) -> dict[str, FetchedFile]:
    return {
        "AGENTS.md": FetchedFile(data=ROOT_NOTES),
        "docs/guide/CLAUDE.md": FetchedFile(data=GUIDE_NOTES),
        "src/AGENTS.md": FetchedFile(data=b"not a folder of a selected file"),
        **extra,
    }


def _guided_world(tmp_path: Path, policy: Policy | None, files: Files | None = None) -> World:
    return build_world(
        tmp_path,
        {"docs/guide/auth.md": AUTH.encode(), "docs/install.md": INSTALL.encode()},
        guidance=policy,
        reader=files or Files(held=_held()),
    )


async def test_the_instruction_files_are_kept_with_the_version_even_outside_the_selection(
    tmp_path: Path,
) -> None:
    files = Files(held=_held())
    world = _guided_world(tmp_path, Policy(keep=True), files)

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert [(i.path, i.content) for i in version.instructions] == [
        ("AGENTS.md", ROOT_NOTES.decode()),
        ("docs/guide/CLAUDE.md", GUIDE_NOTES.decode()),
    ]
    # Each candidate read on its own, bounded per file: the root and the selected files' folders.
    ((asked, most),) = files.asked
    assert asked == [
        "AGENTS.md", "CLAUDE.md", "docs/AGENTS.md", "docs/CLAUDE.md",
        "docs/guide/AGENTS.md", "docs/guide/CLAUDE.md",
    ]  # fmt: skip
    assert most == MAX_INSTRUCTION_FILE_BYTES
    assert [a.path for a in version.articles] == ["docs/guide/auth.md", "docs/install.md"]


@pytest.mark.parametrize("policy", [None, Policy(keep=False)], ids=["no policy", "guidance off"])
async def test_no_instruction_file_is_kept_or_fetched_with_repo_guidance_off(
    tmp_path: Path, policy: Policy | None
) -> None:
    files = Files(held=_held())
    world = _guided_world(tmp_path, policy, files)

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert version.instructions == ()
    assert files.asked == []


async def test_an_oversized_binary_or_linked_out_file_is_left_out_alone_with_a_problem(
    tmp_path: Path,
) -> None:
    held = _held(
        **{
            "CLAUDE.md": FetchedFile(problem="larger than 32768 bytes", code=ProblemCode.TOO_LARGE),
            "docs/AGENTS.md": FetchedFile(data=b"\0"),
            "docs/CLAUDE.md": FetchedFile(
                problem="a link that leads nowhere usable", code=ProblemCode.NOT_A_FILE
            ),
        }
    )
    world = _guided_world(tmp_path, Policy(keep=True), Files(held=held))

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert [i.path for i in version.instructions] == ["AGENTS.md", "docs/guide/CLAUDE.md"]
    problems = {(path, code) for path, code, _ in world.progress.problems}
    assert {
        ("CLAUDE.md", ProblemCode.TOO_LARGE),
        ("docs/AGENTS.md", ProblemCode.BINARY),
        ("docs/CLAUDE.md", ProblemCode.NOT_A_FILE),
    } <= problems


async def test_instruction_files_that_cannot_be_read_are_a_job_problem_not_a_failure(
    tmp_path: Path,
) -> None:
    files = Files(held=_held(), error=RepositoryUnreachableError("down"))
    world = _guided_world(tmp_path, Policy(keep=True), files)

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert version.instructions == ()
    assert ("", ProblemCode.INSTRUCTION_FILES) in {
        (path, code) for path, code, _ in world.progress.problems
    }
    assert not ProblemCode.INSTRUCTION_FILES.is_skip


def test_candidates_are_the_root_and_the_selected_folders_shallowest_first_and_bounded() -> None:
    paths = [f"docs/f{i:02}/x.md" for i in range(MAX_INSTRUCTION_DIRS + 5)] + [".git/x.md"]

    found = instruction_candidates(paths)

    assert found[:4] == ["AGENTS.md", "CLAUDE.md", "docs/AGENTS.md", "docs/CLAUDE.md"]
    assert len(found) == 2 * MAX_INSTRUCTION_DIRS
    assert not [p for p in found if ".git" in p]


SPHINX = Path(__file__).parents[1] / "fixtures" / "sphinx-docs"
"""The fixture Sphinx documentation (README.md there)."""


def _sphinx_files() -> dict[str, bytes]:
    return {
        path.relative_to(SPHINX).as_posix(): path.read_bytes()
        for path in SPHINX.joinpath("doc").rglob("*")
        if path.is_file()
    }


def _rst_world(
    tmp_path: Path,
    files: Mapping[str, bytes],
    *,
    selection: PathSelection | None = None,
    max_import_bytes: int = 2**30,
) -> World:
    return build_world(
        tmp_path,
        files,
        selection=selection or PathSelection.of(["docs/", "doc/build/"]),
        max_import_bytes=max_import_bytes,
        converters=(RestructuredTextConverter(),),
    )


async def test_markdown_and_restructuredtext_are_imported_into_the_same_version(
    tmp_path: Path,
) -> None:
    world = _rst_world(tmp_path, {"docs/auth.md": AUTH.encode(), **_sphinx_files()})

    await world.run(make_job(), world.progress)

    articles = {a.path: a for a in world.catalog.stored[0].articles}
    assert set(articles) == {
        "docs/auth.md",
        "doc/build/index.rst",
        "doc/build/tutorial.rst",
        "doc/build/orm/session.rst",
        "doc/build/orm/_inc/connection_note.rst",
        "doc/build/orm/_inc/pool_sizes.rst",
    }  # no .txt (no path names it), no conf.py, no example .py
    session = articles["doc/build/orm/session.rst"]
    assert session.title == "Using a Store"
    assert session.content.startswith("# Using a Store\n")
    assert "The pool keeps at most `pool_size` connections open." in session.content
    assert "def open_and_add(order):" in session.content
    paths = {c.heading_path for c in session.chunks}
    assert ("Using a Store", "Opening a Store", "Retry policies", "Flush order") in paths
    assert "python+sql" in {lang for c in session.chunks for lang in c.code_languages}
    assert articles["doc/build/tutorial.rst"].title == "Tutorial"
    assert articles["docs/auth.md"].title == "Auth"


async def test_unexpanded_markdown_includes_are_markup_problems_and_the_article_is_verbatim(
    tmp_path: Path,
) -> None:
    text = (
        "# Models\n\n"
        "{!.tmp_examples/models_recursive.md!}\n\n"
        "{!.tmp_examples/models_recursive.md!}\n\n"
        "```markdown\n{!.tmp_examples/fenced.md!}\n```\n"
    )
    world = build_world(tmp_path, {"docs/usage/models.md": text.encode()})

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert article.content == text
    assert world.progress.problems == [
        (
            "docs/usage/models.md",
            ProblemCode.MARKUP,
            "unexpanded Markdown include: .tmp_examples/models_recursive.md",
        )
    ]


@pytest.mark.parametrize(
    ("path", "text"),
    [
        (
            "docs/syntax.rst",
            b"Syntax\n======\n\nMkDocs pulls in {!snippet.md!}.\n\n{!snippet.md!}\n",
        ),
        ("docs/syntax.adoc", b"= Syntax\n\nMkDocs pulls in {!snippet.md!}.\n\n{!snippet.md!}\n"),
    ],
)
async def test_a_literal_include_in_converted_markup_is_text_not_a_problem(
    tmp_path: Path, path: str, text: bytes
) -> None:
    world = build_world(
        tmp_path, {path: text}, converters=(RestructuredTextConverter(), AsciiDocConverter())
    )

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert "{!snippet.md!}" in article.content
    assert world.progress.problems == []


async def test_markup_problems_are_listed_per_file_and_the_article_is_imported(
    tmp_path: Path,
) -> None:
    world = _rst_world(tmp_path, _sphinx_files())

    await world.run(make_job(), world.progress)

    problems = {path: (code, reason) for path, code, reason in world.progress.problems}
    code, reason = problems["doc/build/orm/session.rst"]
    assert code == ProblemCode.MARKUP
    assert "tab-set" in reason
    assert "paramref" in reason
    assert "outside/missing.rst: not among the imported files" in reason
    assert "doc/build/index.rst" not in problems
    assert not ProblemCode.MARKUP.is_skip
    assert "doc/build/orm/session.rst" in {a.path for a in world.catalog.stored[0].articles}


async def test_a_txt_file_is_an_article_only_when_a_path_names_txt(tmp_path: Path) -> None:
    world = _rst_world(tmp_path, _sphinx_files(), selection=PathSelection.of(["doc/build/*.txt"]))

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert (article.path, article.title) == ("doc/build/changelog.txt", "Changelog")


async def test_a_converted_article_is_keyed_by_its_includes_not_its_blob(tmp_path: Path) -> None:
    page = b"Page\n====\n\n.. include:: part.rst\n"
    (tmp_path / "1").mkdir()
    (tmp_path / "2").mkdir()
    first = _rst_world(tmp_path / "1", {"docs/page.rst": page, "docs/part.rst": b"One.\n"})
    second = _rst_world(tmp_path / "2", {"docs/page.rst": page, "docs/part.rst": b"Two.\n"})

    for world in (first, second):
        await world.run(make_job(), world.progress)

    keys = [
        next(a for a in w.catalog.stored[0].articles if a.path == "docs/page.rst").blob_sha
        for w in (first, second)
    ]
    assert keys[0] != keys[1]
    assert keys[0] != git_blob_sha(page)
    assert all(len(key) == 64 for key in keys)


async def test_a_markdown_article_holds_its_docfx_includes_and_changes_with_them(
    tmp_path: Path,
) -> None:
    """#1201: keyed by the files it includes; without one that can be read, by its blob."""
    page = b"---\ntitle: Page\n---\nIntro.\n\n[!INCLUDE [part](part.md)]\n"
    lost = b"# Lost\n\n[!INCLUDE [gone](../other/gone.md)]\n"
    articles = []
    for number, part in enumerate((b"One.\n", b"Two.\n")):
        folder = tmp_path / str(number)
        folder.mkdir()
        files = {"docs/page.md": page, "docs/part.md": part, "docs/lost.md": lost}
        world = build_world(folder, files, includes=DocfxIncludes())
        await world.run(make_job(), world.progress)
        articles.append({a.path: a for a in world.catalog.stored[0].articles})
        ((path, code, reason),) = world.progress.problems
        assert (path, code) == ("docs/lost.md", ProblemCode.MARKUP)
        assert "other/gone.md: not among the imported files" in reason

    first, second = articles
    assert first["docs/page.md"].title == "Page"
    assert first["docs/page.md"].content == "Intro.\n\nOne.\n"
    assert second["docs/page.md"].content == "Intro.\n\nTwo.\n"
    assert first["docs/page.md"].blob_sha != second["docs/page.md"].blob_sha
    assert first["docs/lost.md"].blob_sha == git_blob_sha(lost)
    assert first["docs/lost.md"].content == lost.decode()


@pytest.mark.parametrize(
    ("selection", "target", "read"),
    [
        (PathSelection.of(["docs/"]), "README.md", False),
        (PathSelection.of(["docs/"]), "context7.json", False),
        (PathSelection.of([], ["README.md"]), "README.md", False),
        (PathSelection.of(["docs/", "README.md"]), "README.md", True),
        (PathSelection.of(), "README.md", True),
        (PathSelection.of(["docs/"]), "docs/part.txt", True),
    ],
)
async def test_a_docfx_include_reads_only_the_selected_paths(
    tmp_path: Path, selection: PathSelection, target: str, read: bool
) -> None:
    """The checkout holds the root README and ``context7.json`` whatever the selection says."""
    page = f"# Page\n\n[!INCLUDE [part](~/{target})]\n"
    files = {"docs/page.md": page.encode(), target: b"{}\n"}
    world = build_world(tmp_path, files, selection=selection, includes=DocfxIncludes())

    await world.run(make_job(), world.progress)

    article = next(a for a in world.catalog.stored[0].articles if a.path == "docs/page.md")
    assert article.content == ("# Page\n\n{}\n" if read else page)
    reasons = [reason for _, code, reason in world.progress.problems if code == ProblemCode.MARKUP]
    refused = f"DocFX: include {target}: not among the imported files"
    assert reasons == ([] if read else [refused])


async def test_docfx_includes_count_toward_the_import_byte_budget(tmp_path: Path) -> None:
    page, part = b"[!INCLUDE [part](part.md)]\n\n" * 3, b"x" * 400 + b"\n"
    world = build_world(
        tmp_path,
        {"docs/page.md": page, "docs/part.md": part},
        includes=DocfxIncludes(),
        max_import_bytes=len(page) + 3 * len(part),
    )

    with pytest.raises(ImportTooLargeError):
        await world.run(make_job(), world.progress)


async def test_includes_count_toward_the_import_byte_budget(tmp_path: Path) -> None:
    page = b"Page\n====\n\n" + b".. include:: part.rst\n\n" * 3
    part = b"x" * 400 + b"\n"
    world = _rst_world(
        tmp_path,
        {"docs/page.rst": page, "docs/part.rst": part},
        selection=PathSelection.of(["docs/page.rst"]),
        max_import_bytes=len(page) + 2 * len(part),
    )

    with pytest.raises(ImportTooLargeError):
        await world.run(make_job(), world.progress)


async def test_without_a_converter_restructuredtext_is_skipped_with_a_reason(
    tmp_path: Path,
) -> None:
    world = build_world(tmp_path, {"docs/a.rst": b"A\n=\n", "docs/b.md": b"# B\n"})

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/b.md"]
    assert [(p, c) for p, c, _ in world.progress.problems] == [
        ("docs/a.rst", ProblemCode.UNREADABLE)
    ]


async def test_a_restructuredtext_file_over_the_article_cap_is_skipped_like_markdown(
    tmp_path: Path,
) -> None:
    big = b"Big\n===\n\n" + b"x" * 100
    world = build_world(
        tmp_path,
        {"docs/ok.rst": b"Ok\n==\n", "docs/big.rst": big, "docs/big.md": b"x" * 100},
        max_bytes=50,
        converters=(RestructuredTextConverter(),),
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/ok.rst"]
    assert {(p, c) for p, c, _ in world.progress.problems} == {
        ("docs/big.rst", ProblemCode.TOO_LARGE),
        ("docs/big.md", ProblemCode.TOO_LARGE),
    }


async def test_asciidoc_is_imported_beside_markdown_with_its_includes_and_attributes(
    tmp_path: Path,
) -> None:
    files = {
        "docs/guide.adoc": (
            b"= Guide\n:product: Keycloak\ninclude::attrs.adoc[]\n\n"
            b"{product} {version} starts.\n\n== Start\n\nRun it.\n"
        ),
        "docs/attrs.adoc": b":version: 26.0\n",
        "docs/b.md": b"# B\n",
    }
    world = build_world(
        tmp_path, files, converters=(RestructuredTextConverter(), AsciiDocConverter())
    )

    await world.run(make_job(), world.progress)

    articles = {a.path: a for a in world.catalog.stored[0].articles}
    assert set(articles) == {"docs/guide.adoc", "docs/attrs.adoc", "docs/b.md"}
    guide = articles["docs/guide.adoc"]
    assert guide.title == "Guide"
    assert "Keycloak 26.0 starts." in guide.content
    assert [c.heading_path for c in guide.chunks][-1] == ("Guide", "Start")
    # The key is not the blob: the included file's text is part of it.
    assert guide.blob_sha != git_blob_sha(files["docs/guide.adoc"])


async def test_an_asciidoc_include_that_cannot_be_read_is_a_capped_markup_note(
    tmp_path: Path,
) -> None:
    files = {"docs/guide.adoc": b"= Guide\n\ninclude::missing.adoc[]\n"}
    world = build_world(
        tmp_path, files, converters=(RestructuredTextConverter(), AsciiDocConverter())
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/guide.adoc"]
    ((path, code, reason),) = world.progress.problems
    assert (path, code) == ("docs/guide.adoc", ProblemCode.MARKUP)
    assert "missing.adoc" in reason
    # Not a skip: it shares MAX_JOB_NOTES with the other notes on imported articles.
    assert ProblemCode.MARKUP.is_article_note
    assert not ProblemCode.MARKUP.is_skip


async def test_without_an_asciidoc_converter_asciidoc_is_skipped_with_a_reason(
    tmp_path: Path,
) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.adoc": b"= A\n", "docs/b.md": b"# B\n"},
        converters=(RestructuredTextConverter(),),
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/b.md"]
    assert [(p, c, r) for p, c, r in world.progress.problems] == [
        ("docs/a.adoc", ProblemCode.UNREADABLE, "AsciiDoc is not converted here")
    ]


async def test_docbook_is_imported_and_a_file_that_is_no_docbook_is_skipped_with_why(
    tmp_path: Path,
) -> None:
    files = {
        "doc/ddl.sgml": b"<chapter><title>Data Definition</title><sect1><title>Tables</title>"
        b"<para>Use <command>CREATE TABLE</command>.</para></sect1></chapter>",
        "doc/filelist.sgml": b'<!ENTITY ddl SYSTEM "ddl.sgml">\n',
        "doc/pom.xml": b"<project><artifactId>x</artifactId></project>",
        "doc/b.md": b"# B\n",
    }
    world = build_world(
        tmp_path,
        files,
        selection=PathSelection.of(["doc/**", "doc/*.xml"]),
        indexers=(DocBookIndexer(),),
    )

    await world.run(make_job(), world.progress)

    articles = {a.path: a for a in world.catalog.stored[0].articles}
    assert set(articles) == {"doc/ddl.sgml", "doc/b.md"}
    assert articles["doc/ddl.sgml"].title == "Data Definition"
    assert "Use `CREATE TABLE`." in articles["doc/ddl.sgml"].content
    assert [c.heading_path for c in articles["doc/ddl.sgml"].chunks][-1] == (
        "Data Definition",
        "Tables",
    )
    assert sorted(world.progress.problems) == [
        ("doc/filelist.sgml", ProblemCode.UNPARSABLE, "not DocBook: no root element"),
        ("doc/pom.xml", ProblemCode.UNPARSABLE, "not DocBook: root element <project>"),
    ]


DOCBOOK = {
    "docs/a.sgml": b'<chapter><title>A</title><para>&v; <xref linkend="z"/></para></chapter>',
    "docs/b.sgml": b"<chapter><title>B</title><para>alone</para></chapter>",
    "docs/book.sgml": b"<!DOCTYPE book [<!ENTITY % v SYSTEM 'v.ent'> %v;]>"
    b"<book><title>K</title></book>",
    "docs/v.ent": b'<!ENTITY v "18">',
    "docs/z.sgml": b'<chapter id="z"><title>Zed</title></chapter>',
}
"""Four DocBook files, a.sgml taking from two others, and a file of declarations."""


class CountingIndexer(DocBookIndexer):
    """The real indexer, counting how often it runs and listing the articles it is given."""

    def __init__(self) -> None:
        self.indexed: list[list[str]] = []

    def index(self, sources: Iterable[tuple[str, str]], files: IncludedFiles) -> DocBookConverter:
        self.indexed.append([path for path, _ in sources])
        return super().index(sources, files)


async def test_docbook_files_take_from_files_of_other_batches_through_one_index(
    tmp_path: Path,
) -> None:
    indexer = CountingIndexer()
    world = build_world(tmp_path, DOCBOOK, indexers=(indexer,))
    world.run = replace(world.run, batch_files=1)

    await world.run(make_job(), world.progress)

    articles = {a.path: a.content for a in world.catalog.stored[0].articles}
    assert articles["docs/a.sgml"] == "# A\n\n18 [Zed](z.sgml#zed)\n"
    assert indexer.indexed == [["docs/a.sgml", "docs/b.sgml", "docs/book.sgml", "docs/z.sgml"]]
    assert world.progress.problems == []


@pytest.mark.parametrize(
    ("path", "old", "new"), [("docs/z.sgml", b"Zed", b"New"), ("docs/v.ent", b"18", b"19")]
)
async def test_a_change_in_one_docbook_file_cuts_again_only_what_uses_it(
    tmp_path: Path, path: str, old: bytes, new: bytes
) -> None:
    (tmp_path / "1").mkdir()
    (tmp_path / "2").mkdir()
    first = build_world(tmp_path / "1", DOCBOOK, indexers=(DocBookIndexer(),))
    await first.run(make_job(), first.progress)
    changed = {**DOCBOOK, path: DOCBOOK[path].replace(old, new)}
    second = build_world(tmp_path / "2", changed, indexers=(DocBookIndexer(),))
    second.chunks.known_sets = {
        a.blob_sha: tuple(a.chunks) for a in first.catalog.stored[0].articles
    }

    await second.run(make_job(), second.progress)

    assert set(second.chunker.chunked) == {"docs/a.sgml", path} - {"docs/v.ent"}
    articles = {a.path: a.content for a in second.catalog.stored[0].articles}
    assert new.decode() in articles["docs/a.sgml"]


async def test_the_docbook_index_reads_only_what_the_import_may_read(tmp_path: Path) -> None:
    indexer = CountingIndexer()
    world = build_world(tmp_path, DOCBOOK, indexers=(indexer,))
    world.gateway.left = ("docs/z.sgml",)  # another file's text is on the disk under this name

    await world.run(make_job(), world.progress)

    articles = {a.path: a.content for a in world.catalog.stored[0].articles}
    assert articles["docs/a.sgml"] == "# A\n\n18 z\n"
    assert indexer.indexed == [["docs/a.sgml", "docs/b.sgml", "docs/book.sgml"]]


async def test_an_import_without_docbook_indexes_nothing(tmp_path: Path) -> None:
    indexer = CountingIndexer()
    world = build_world(tmp_path, {"docs/a.md": b"# A\n"}, indexers=(indexer,))

    await world.run(make_job(), world.progress)

    assert indexer.indexed == []


async def test_docbook_files_over_the_import_byte_budget_fail_it_while_they_are_indexed(
    tmp_path: Path,
) -> None:
    indexer = CountingIndexer()
    world = build_world(tmp_path, DOCBOOK, max_import_bytes=150, indexers=(indexer,))
    world.run = replace(world.run, batch_files=1)

    with pytest.raises(ImportTooLargeError):
        await world.run(make_job(), world.progress)

    assert indexer.indexed == []
    assert world.catalog.stored == []


async def test_without_a_docbook_converter_docbook_is_skipped_with_a_reason(
    tmp_path: Path,
) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.sgml": b"<chapter><title>A</title></chapter>", "docs/b.md": b"# B\n"},
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
    )

    await world.run(make_job(), world.progress)

    assert [a.path for a in world.catalog.stored[0].articles] == ["docs/b.md"]
    assert [(p, c, r) for p, c, r in world.progress.problems] == [
        ("docs/a.sgml", ProblemCode.UNREADABLE, "DocBook is not converted here")
    ]


async def test_restructuredtext_files_count_toward_the_import_byte_budget(tmp_path: Path) -> None:
    world = build_world(
        tmp_path,
        {"docs/a.rst": b"A\n=\n\n" + b"a" * 60, "docs/b.rst": b"B\n=\n\n" + b"b" * 60},
        max_import_bytes=100,
        converters=(RestructuredTextConverter(),),
    )

    with pytest.raises(ImportTooLargeError):
        await world.run(make_job(), world.progress)

    assert world.log == []


async def test_an_article_includes_at_most_max_includes_files(tmp_path: Path) -> None:
    extra = 5
    parts = {f"docs/p{n}.rst": f"Part {n}.\n".encode() for n in range(MAX_INCLUDES + extra)}
    page = b"Page\n====\n\n" + b"".join(
        f".. include:: p{n}.rst\n\n".encode() for n in range(MAX_INCLUDES + extra)
    )
    world = _rst_world(
        tmp_path, {"docs/page.rst": page, **parts}, selection=PathSelection.of(["docs/page.rst"])
    )

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert f"Part {MAX_INCLUDES - 1}." in article.content
    assert f"Part {MAX_INCLUDES}." not in article.content
    (problem,) = [reason for _, c, reason in world.progress.problems if c == ProblemCode.MARKUP]
    assert f"more than {MAX_INCLUDES} files included" in problem


async def test_an_include_over_the_article_cap_is_a_problem_not_a_failure(
    tmp_path: Path,
) -> None:
    page = b"Page\n====\n\n.. include:: big.rst\n\nAfter.\n"
    world = build_world(
        tmp_path,
        {"docs/page.rst": page, "docs/big.rst": b"x" * 200},
        selection=PathSelection.of(["docs/page.rst"]),
        max_bytes=100,
        converters=(RestructuredTextConverter(),),
    )

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert "After." in article.content
    assert "xxx" not in article.content
    assert any("larger than 100 bytes" in r for _, c, r in world.progress.problems)


async def test_the_includes_of_one_article_share_its_byte_budget(tmp_path: Path) -> None:
    page = b"Page\n====\n\n.. include:: one.rst\n\n.. include:: two.rst\n"
    world = build_world(
        tmp_path,
        {"docs/page.rst": page, "docs/one.rst": b"One " * 20, "docs/two.rst": b"Two " * 20},
        selection=PathSelection.of(["docs/page.rst"]),
        max_bytes=100,
        converters=(RestructuredTextConverter(),),
    )

    await world.run(make_job(), world.progress)

    (article,) = world.catalog.stored[0].articles
    assert "One One" in article.content
    assert "Two" not in article.content
    assert any("add up to more than 100 bytes" in r for _, c, r in world.progress.problems)


async def test_a_markdown_only_import_is_the_same_with_or_without_the_converter(
    tmp_path: Path,
) -> None:
    """The retrieval eval's corpus is Markdown: the reStructuredText converter changes nothing."""
    files = {"docs/auth.md": AUTH.encode(), "docs/install.md": INSTALL.encode()}
    (tmp_path / "with").mkdir()
    (tmp_path / "without").mkdir()
    with_converter = _rst_world(tmp_path / "with", files, selection=PathSelection.of(["docs/"]))
    without = build_world(tmp_path / "without", files)

    for world in (with_converter, without):
        await world.run(make_job(), world.progress)

    assert with_converter.catalog.stored[0].articles == without.catalog.stored[0].articles


# ---------------------------------------------------------------- project logos (#504)


def png_of(width: int, height: int) -> bytes:
    """A PNG header that says ``width`` x ``height`` (nothing is decoded)."""
    return b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + width.to_bytes(4) + height.to_bytes(4)


EVIL_LOGO = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="steal()">'
    b'<script>steal()</script><circle r="4" fill="#f00"/></svg>'
)
README_WITH_LOGO = (
    b'<p align="center"><img src="docs/img/acme-logo.svg" alt="Acme"></p>\n\n'
    b"# Acme\n\nPayments for everyone.\n"
)


@dataclass(slots=True)
class Logos:
    """A ``LibraryLogos`` double: which version is the default, and what was offered."""

    default: str = "v1"
    offered: list[tuple[str, str, ProjectLogo | None]] = field(default_factory=list)
    error: Exception | None = None

    async def wants_logo(self, library: str, ref: str) -> bool:
        del library
        return ref == self.default

    async def offer_logo(self, *, library: str, ref: str, logo: ProjectLogo | None) -> None:
        if self.error is not None:
            raise self.error
        self.offered.append((library, ref, logo))


def _logo_world(
    tmp_path: Path,
    held: Mapping[str, FetchedFile],
    logos: Logos,
    *,
    readme: bytes = b"# Acme\n\nPayments.\n",
    kind: JobKind = JobKind.IMPORT,
) -> tuple[World, Files]:
    files = Files(held=held)
    world = build_world(
        tmp_path,
        {"README.md": readme, "docs/install.md": INSTALL.encode()},
        reader=files,
        logos=logos,
        kind=kind,
    )
    return world, files


@pytest.mark.parametrize("kind", [JobKind.IMPORT, JobKind.REFRESH])
async def test_the_default_versions_readme_logo_is_offered_cleaned_from_outside_the_selection(
    tmp_path: Path, kind: JobKind
) -> None:
    logos = Logos()
    held = {
        "docs/img/acme-logo.svg": FetchedFile(data=EVIL_LOGO),
        "logo.png": FetchedFile(data=png_of(64, 64)),
    }
    world, files = _logo_world(tmp_path, held, logos, readme=README_WITH_LOGO, kind=kind)

    await world.run(make_job(), world.progress)

    ((library, ref, logo),) = logos.offered
    assert (library, ref) == ("/a/b", "v1")
    assert logo is not None
    assert (logo.path, logo.content_type) == ("docs/img/acme-logo.svg", "image/svg+xml")
    assert b"<circle" in logo.data
    assert b"script" not in logo.data
    assert b"onload" not in logo.data
    # The README's logo first, then the conventional files; each read on its own, bounded.
    ((asked, most),) = files.asked
    assert asked == ["docs/img/acme-logo.svg", *LOGO_FILES]
    assert most == MAX_LOGO_BYTES
    assert "catalog describe" in world.log  # the version is published as ever


async def test_a_conventional_file_is_the_logo_when_the_readme_shows_none(tmp_path: Path) -> None:
    logos = Logos()
    held = {
        "docs/assets/logo.png": FetchedFile(data=png_of(1, 1)),  # a spacer, not a logo
        ".github/logo.png": FetchedFile(data=png_of(128, 64)),
    }
    world, _ = _logo_world(tmp_path, held, logos)

    await world.run(make_job(), world.progress)

    ((_, _, logo),) = logos.offered
    assert logo is not None
    assert (logo.path, logo.content_type, logo.data) == (
        ".github/logo.png",
        "image/png",
        png_of(128, 64),
    )


async def test_a_version_without_a_usable_logo_offers_none(tmp_path: Path) -> None:
    logos = Logos()
    held = {
        "logo.svg": FetchedFile(problem="larger than 524288 bytes", code=ProblemCode.TOO_LARGE),
        "logo.png": FetchedFile(data=b"GIF89a" + b"\0" * 20),
        "assets/logo.svg": FetchedFile(data=b"<html><script>steal()</script></html>"),
        "docs/assets/logo.png": FetchedFile(data=png_of(8000, 10)),
    }
    world, _ = _logo_world(tmp_path, held, logos)

    await world.run(make_job(), world.progress)

    assert logos.offered == [("/a/b", "v1", None)]


async def test_only_the_default_version_looks_for_a_logo(tmp_path: Path) -> None:
    logos = Logos(default="v2")
    world, files = _logo_world(tmp_path, {"logo.png": FetchedFile(data=png_of(64, 64))}, logos)

    await world.run(make_job(), world.progress)

    assert files.asked == []
    assert logos.offered == []


@pytest.mark.parametrize(
    "failure",
    ["files", "catalog"],
    ids=["the files cannot be read", "the catalog refuses the logo"],
)
async def test_a_logo_never_fails_the_import(tmp_path: Path, failure: str) -> None:
    logos = Logos(error=RuntimeError("catalog down") if failure == "catalog" else None)
    world, files = _logo_world(tmp_path, {"logo.png": FetchedFile(data=png_of(64, 64))}, logos)
    if failure == "files":
        files.error = RepositoryUnreachableError("connection refused")

    await world.run(make_job(), world.progress)

    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]
    assert logos.offered == []


# ---------------------------------------------------------------- the README parser (#887)
# What an import does with the README's summary, through the ``ReadmeParser`` port; the parser
# alone: test_readme_parser.py.


class Exploding:
    """A README parser that raises on every README."""

    def summarize(self, source: str) -> ReadmeSummary:
        raise RecursionError(source)


@pytest.mark.parametrize("failure", ["the parser raises", "not UTF-8", "a link", "too big"])
async def test_an_unusable_readme_keeps_the_articles_and_the_conventional_logo(
    tmp_path: Path, failure: str
) -> None:
    files = {"docs/install.md": INSTALL.encode(), "secret.md": README_WITH_LOGO}
    links: dict[str, str] = {}
    parser: ReadmeParser = PARSER
    match failure:
        case "the parser raises":
            files["README.md"] = README_WITH_LOGO
            parser = Exploding()
        case "not UTF-8":
            files["README.md"] = b"\xff" + README_WITH_LOGO
        case "a link":
            links["README.md"] = "secret.md"
        case _:
            files["README.md"] = README_WITH_LOGO + b"x" * 2048
    logos, reader = Logos(), Files(held={"logo.png": FetchedFile(data=png_of(64, 64))})
    world = build_world(
        tmp_path, files, links=links, max_bytes=2048, reader=reader, logos=logos, readme=parser
    )

    await world.run(make_job(), world.progress)

    (version,) = world.catalog.stored
    assert [(a.path, a.title) for a in version.articles] == [("docs/install.md", "Install")]
    assert all(article.chunks for article in version.articles)
    assert world.log[-2:] == ["catalog activate m1", "catalog describe"]
    assert world.catalog.described == [("/a/b", "v1", None, None)]
    assert world.progress.problems == []  # an unusable README is not listed as a problem
    # No README logo: only the conventional files are tried, and the first usable one is kept.
    assert reader.asked == [(list(LOGO_FILES), MAX_LOGO_BYTES)]
    ((_, _, logo),) = logos.offered
    assert logo is not None
    assert logo.path == "logo.png"


async def test_the_readmes_first_logos_are_tried_in_order_before_the_conventional_files(
    tmp_path: Path,
) -> None:
    sources = [f"brand/{n}-logo.png" for n in range(MAX_README_LOGOS + 2)]
    images = "\n".join(f'<img src="{source}">' for source in sources)
    readme = f"{images}\n\n# Acme\n\nPayments.\n".encode()
    usable = FetchedFile(data=png_of(64, 64))
    logos = Logos()
    held = {sources[MAX_README_LOGOS - 1]: usable, sources[-1]: usable, "logo.png": usable}
    world, files = _logo_world(tmp_path, held, logos, readme=readme)

    await world.run(make_job(), world.progress)

    assert files.asked == [([*sources[:MAX_README_LOGOS], *LOGO_FILES], MAX_LOGO_BYTES)]
    ((_, _, logo),) = logos.offered
    assert logo is not None
    assert logo.path == sources[MAX_README_LOGOS - 1]  # the last one the README may offer
    assert world.catalog.described == [("/a/b", "v1", "Acme", "Payments.")]


async def test_a_resumed_import_offers_the_readme_summary_its_first_run_read(
    tmp_path: Path,
) -> None:
    world = build_world(tmp_path, {"docs/a.md": INSTALL.encode(), "README.md": README})
    checkpoints = InMemoryCheckpoints()
    world.run = replace(world.run, checkpoints=checkpoints)
    world.chunks.fail_at = "index m1"
    with pytest.raises(RuntimeError):
        await world.run(make_job(), world.progress)
    assert world.catalog.described == []

    world.chunks.fail_at = None
    resumed = checkpoints.resumed()
    # The README is not read again: a parser that raises would leave the summary empty.
    world.run = replace(world.run, checkpoints=resumed, markup=MarkupReaders(readme=Exploding()))
    await world.run(make_job(), world.progress)

    assert "read the README, context7.json and the images" not in resumed.ran
    assert world.catalog.described == [("/a/b", "v1", "Acme", "A payments SDK.")]
