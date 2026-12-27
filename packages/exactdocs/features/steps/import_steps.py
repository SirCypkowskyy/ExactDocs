"""Steps for importing the fixture docs repository through the app's own job worker."""

import asyncio
import tempfile
import threading
import time
from collections.abc import AsyncGenerator, Sequence
from contextlib import AbstractAsyncContextManager, ExitStack, asynccontextmanager
from dataclasses import replace
from http import HTTPStatus
from pathlib import Path

from behave import given, then, when
from behave.runner import Context
from fastapi.testclient import TestClient
from pydantic import SecretStr

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.ingestion.adapters.driven.git_cli import GitCli
from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.dtos import EnqueueJobCommand
from exactdocs.ingestion.errors import RepositoryUnreachableError
from exactdocs.ingestion.models import ArticleChunk, ChunkingConfig, ParsedArticle, RefKind
from steps.http_steps import DEMO_COOKIE, OfflineGit, store_demo_catalog

LIBRARY = "/fixture/docs-repo"
# Selected by "docs/" yet not imported: skipped and listed with a reason (latin1.md is decoded).
UNREADABLE = [
    "docs/legacy/binary.md",
    "docs/legacy/undecodable.md",
    "docs/reference/oversized.md",
]
JOB_SECONDS = 60


class SwitchableGit:
    """The real git, until a scenario makes fetching fail (a server that went away).

    ``held`` makes a fetch wait until it is cleared, so a scenario can look at what is served
    while a job is under way.
    """

    def __init__(self, git: GitCli) -> None:
        self.git = git
        self.failing = False
        self.released = threading.Event()
        self.released.set()

    @property
    def held(self) -> bool:
        return not self.released.is_set()

    @held.setter
    def held(self, value: bool) -> None:
        if value:
            self.released.clear()
        else:
            self.released.set()

    def fetch(self, *args: object, **kwargs: object):
        if self.failing:
            reason = "connection refused"
            raise RepositoryUnreachableError(reason)
        return self._after_hold(self.git.fetch(*args, **kwargs))  # ty: ignore[invalid-argument-type]

    @asynccontextmanager
    async def _after_hold(self, fetch: AbstractAsyncContextManager[Path]) -> AsyncGenerator[Path]:
        await asyncio.to_thread(self.released.wait, JOB_SECONDS)
        async with fetch as folder:
            yield folder

    def fetch_files(self, *args: object, **kwargs: object):
        if self.failing:
            reason = "connection refused"
            raise RepositoryUnreachableError(reason)
        return self.git.fetch_files(*args, **kwargs)  # ty: ignore[invalid-argument-type]

    def left_out(self, folder: Path) -> tuple[str, ...]:
        return self.git.left_out(folder)


class HeldChunker:
    """The real chunker; ``held`` makes cutting wait until it is cleared (it runs in a thread).

    Every chunker it hands out (one per chunking config) waits on the same switch, and raises
    on the articles at ``failing`` (a file the chunker cannot cut, #430).
    """

    def __init__(
        self,
        inner: MarkdownChunker,
        released: threading.Event | None = None,
        failing: set[str] | None = None,
    ) -> None:
        self.inner = inner
        self.released = released or threading.Event()
        self.failing = set() if failing is None else failing
        if released is None:
            self.released.set()

    @property
    def held(self) -> bool:
        return not self.released.is_set()

    @held.setter
    def held(self, value: bool) -> None:
        if value:
            self.released.clear()
        else:
            self.released.set()

    @property
    def config_hash(self) -> str:
        return self.inner.config_hash

    def configured(self, config: ChunkingConfig) -> HeldChunker:
        return HeldChunker(self.inner.configured(config), self.released, self.failing)

    def chunk(self, article: ParsedArticle) -> Sequence[ArticleChunk]:
        self.released.wait(JOB_SECONDS)
        if article.path in self.failing:
            raise IndexError(article.path)
        return self.inner.chunk(article)


class SwitchableRenames:
    """The real rename detection, until a scenario makes git unable to compare two commits."""

    def __init__(self, git: GitCli) -> None:
        self.git = git
        self.failing = False

    async def renames(self, *args: object, **kwargs: object):
        if self.failing:
            reason = "it took too long"
            raise RepositoryUnreachableError(reason)
        return await self.git.renames(*args, **kwargs)  # ty: ignore[invalid-argument-type]


def _repo(context: Context):
    """The repository the scenario imports: its own (``import_repo``) or the fixture."""
    return getattr(context, "import_repo", context.fixture_repo)


def _commit(context: Context, ref: str) -> str:
    return context.fixture_git("rev-parse", f"{ref}^{{commit}}", cwd=_repo(context).path)


def articles_of(context: Context, ref: str) -> list[dict]:
    """Every article of a version, over the paged listing."""
    found, cursor = [], None
    while True:
        params = {"ref": ref, "limit": 100} | ({"cursor": cursor} if cursor else {})
        response = context.client.get(f"/api/v1/libraries{LIBRARY}/articles", params=params)
        assert response.status_code == HTTPStatus.OK, response.text
        body = response.json()
        found += body["articles"]
        cursor = body["next_cursor"]
        if not cursor:
            return found


def wait_for_job(context: Context, job_id: str) -> dict:
    deadline = time.monotonic() + JOB_SECONDS
    while time.monotonic() < deadline:
        job = context.client.get(f"/api/v1/jobs/{job_id}").json()
        if job["state"] in {"succeeded", "failed"}:
            context.job = job
            return job
        time.sleep(0.02)
    message = "the import job did not finish"
    raise AssertionError(message)


def import_version(context: Context, ref: str, **settings: object) -> None:
    """Add the library at ``ref`` the first time; later, queue another version of it."""
    commit = _commit(context, ref)
    if context.library_added:
        added = context.container.ingestion.enqueue_job
        job = context.client.portal.call(
            added,
            EnqueueJobCommand(
                kind="import",
                library=LIBRARY,
                version=ref,
                commit_sha=commit,
                ref_kind=RefKind.TAG,
            ),
        )
        job_id = job.id
    else:
        body = {"url": _repo(context).file_url, "ref": ref, **settings}
        response = context.client.post("/api/v1/libraries", json=body)
        assert response.status_code == HTTPStatus.CREATED, response.text
        job_id = response.json()["job_id"]
        context.library_added = True
    wait_for_job(context, job_id)


@given("ExactDocs imports the fixture docs repository")
def step_running(context: Context) -> None:
    start(context)


def start(
    context: Context,
    max_image_bytes: int | None = None,
    secret_key: str | None = None,
    auto_sync_schedule: str | None = None,
    max_fetch_bytes: int | None = None,
    max_import_bytes: int | None = None,
) -> None:
    # A scenario that starts over with other settings stops the instance it had first: a
    # process runs one job worker.
    if (earlier := getattr(context, "instance", None)) is not None:
        earlier.close()
    stack = ExitStack()
    context.add_cleanup(stack.close)
    context.instance = stack
    data_dir = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-")))
    settings = Settings(data_dir=data_dir)
    if secret_key is not None:
        settings.secret_key = SecretStr(secret_key)
    if max_image_bytes is not None:
        settings.max_image_bytes = max_image_bytes
    if auto_sync_schedule is not None:
        settings.auto_sync_schedule = auto_sync_schedule
    if max_import_bytes is not None:
        settings.max_import_bytes = max_import_bytes
    context.settings = settings
    asyncio.run(store_demo_catalog(settings))
    git = GitCli.locate()
    if max_fetch_bytes is not None:
        git = replace(git, max_fetch_bytes=max_fetch_bytes)
    context.git = SwitchableGit(git)
    context.renames = SwitchableRenames(git)
    context.chunker = HeldChunker(MarkdownChunker())
    context.container = Container.build(
        settings,
        remote=OfflineGit(git),
        gateway=context.git,
        renames=context.renames,
        chunker=context.chunker,
    )
    context.library_added = False
    context.client = stack.enter_context(
        TestClient(
            create_app(context.container),
            base_url="http://localhost",
            cookies={SESSION_COOKIE: DEMO_COOKIE},
        )
    )


@given('"{target}" is imported')
def step_given_imported(context: Context, target: str) -> None:
    given_imported(context, target)


@given('"{target}" is imported with a chunk at every heading')
def step_given_imported_every_heading(context: Context, target: str) -> None:
    given_imported(context, target, chunking={"split_level": 6, "max_chars": None})


def given_imported(context: Context, target: str, **settings: object) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    import_version(context, ref, include_paths=["docs/"], **settings)
    assert context.job["state"] == "succeeded", context.job
    context.served = {ref: [a["path"] for a in articles_of(context, ref)]}
    context.commits = {ref: version_commit(context, ref)}


def version_commit(context: Context, ref: str) -> str:
    response = context.client.get(f"/api/v1/libraries{LIBRARY}/versions/{ref}")
    assert response.status_code == HTTPStatus.OK, response.text
    return response.json()["commit_sha"]


@when('"{paths}" of the fixture repository at "{ref}" is imported')
def step_import(context: Context, paths: str, ref: str) -> None:
    import_version(context, ref, include_paths=[paths])


@given('branch "{branch}" adds "{path}" with an unexpanded Markdown include "{target}"')
def step_add_markdown_include(context: Context, branch: str, path: str, target: str) -> None:
    directive = f"{{!{target}!}}"
    text = f"# Generated example\n\n{directive}\n\n{directive}\n\n```markdown\n{directive}\n```\n"
    _add_on_branch(context, branch, path, text, "docs: add a Markdown include")


@given('branch "{branch}" adds "{path}" with a DocFX include of "{target}" that says "{sentence}"')
def step_add_docfx_include(
    context: Context, branch: str, path: str, target: str, sentence: str
) -> None:
    repo = context.fixture_repo.path
    text = f"# Keys\n\n[!INCLUDE [steps](~/{target})]\n"
    _add_on_branch(context, branch, path, text, "docs: include the steps")
    context.fixture_git("checkout", "-q", branch, cwd=repo)
    included = repo / target
    included.parent.mkdir(parents=True, exist_ok=True)
    included.write_text(f"---\nms.topic: include\n---\n{sentence}\n", encoding="utf-8")
    context.fixture_git("add", target, cwd=repo)
    context.fixture_git("-c", "user.name=Fixture", "-c", "user.email=f@exactdocs.invalid",
                        "commit", "-q", "-m", "docs: the shared steps", cwd=repo)  # fmt: skip
    context.fixture_git("checkout", "-q", "main", cwd=repo)


@given('branch "{branch}" adds "{path}" whose prose holds the literal text "{literal}"')
def step_add_literal_text(context: Context, branch: str, path: str, literal: str) -> None:
    heading = "= Syntax" if path.endswith(".adoc") else "Syntax\n======"
    text = (
        f"{heading}\n\nMkDocs pulls a file in with {literal} on a line of its own.\n\n{literal}\n"
    )
    _add_on_branch(context, branch, path, text, "docs: document the include syntax")


def _add_on_branch(context: Context, branch: str, path: str, text: str, message: str) -> None:
    repo = context.fixture_repo.path
    context.fixture_git("checkout", "-q", "-b", branch, "next", cwd=repo)
    article = repo / path
    article.parent.mkdir(parents=True, exist_ok=True)
    article.write_text(text, encoding="utf-8")
    context.fixture_git("add", path, cwd=repo)
    context.fixture_git("-c", "user.name=Fixture", "-c", "user.email=f@exactdocs.invalid",
                        "commit", "-q", "-m", message, cwd=repo)  # fmt: skip
    context.fixture_git("checkout", "-q", "main", cwd=repo)


@when('"{paths}" of the fixture repository at "{ref}" is imported excluding "{exclusion}"')
def step_import_excluding(context: Context, paths: str, ref: str, exclusion: str) -> None:
    import_version(context, ref, include_paths=[paths], exclude_paths=[exclusion])


@when('"{paths}" of the fixture repository at "{ref}" is imported with the tag rule "{rule}"')
def step_import_tagged(context: Context, paths: str, ref: str, rule: str) -> None:
    pattern, tag = rule.split(" -> ")
    import_version(
        context, ref, include_paths=[paths], tag_rules=[{"pattern": pattern, "tag": tag}]
    )


@when('"{ref}" is imported again')
def step_again(context: Context, ref: str) -> None:
    context.chunks_before = _search_all(context, ref)
    import_version(context, ref)
    assert context.job["state"] == "succeeded", context.job


@when('a re-import of "{ref}" fails before activation')
def step_fail(context: Context, ref: str) -> None:
    context.git.failing = True
    # The branch "moved": the job is pinned to a newer commit than the one that is served.
    context.moved_to = _commit(context, "v1.4.0")
    commit = context.moved_to
    job = context.client.portal.call(
        context.container.ingestion.enqueue_job,
        EnqueueJobCommand(
            kind="import",
            library=LIBRARY,
            version=ref,
            commit_sha=commit,
            ref_kind=RefKind.BRANCH,
        ),
    )
    wait_for_job(context, job.id)
    assert context.job["state"] == "failed", context.job
    assert "unreachable" in context.job["error"], context.job


@then("the import succeeds and reports every file as processed")
def step_succeeds(context: Context) -> None:
    job = context.job
    assert job["state"] == "succeeded", job
    assert job["total"] > 0
    assert job["done"] == job["total"], job


@then('"{target}" lists every selected article')
def step_lists_all(context: Context, target: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    tree = context.fixture_git(
        "ls-tree", "-r", "--name-only", ref, "--", "docs", cwd=context.fixture_repo.path
    ).splitlines()
    expected = sorted(p for p in tree if p.endswith((".md", ".mdx")) and p not in UNREADABLE)
    assert [a["path"] for a in articles_of(context, ref)] == expected


def _search_all(context: Context, ref: str) -> list[tuple[str, str]]:
    """(chunk ID, commit SHA) of every hit for a few words that the fixture articles share."""
    hits = []
    for word in ("token", "install", "configuration", "guide", "client"):
        response = context.client.get(
            f"/api/v1/libraries{LIBRARY}/search", params={"q": word, "ref": ref, "limit": 50}
        )
        assert response.status_code == HTTPStatus.OK, response.text
        hits += [(r["chunk_id"], r["commit_sha"]) for r in response.json()["results"]]
    return sorted(set(hits))


@then('every article and chunk carries the commit SHA of "{ref}"')
def step_commit(context: Context, ref: str) -> None:
    commit = _commit(context, ref)
    detail = context.client.get(
        f"/api/v1/libraries{LIBRARY}/article", params={"ref": ref, "path": "docs/guide/auth.md"}
    ).json()
    assert detail["commit_sha"] == commit, detail
    hits = _search_all(context, ref)
    assert hits
    assert {sha for _, sha in hits} == {commit}, hits


@then("the import succeeds")
def step_import_succeeds(context: Context) -> None:
    assert context.job["state"] == "succeeded", context.job


@then('the job lists no problem for "{path}"')
def step_no_problem(context: Context, path: str) -> None:
    assert not [p for p in context.job["problems"] if p["path"] == path], context.job["problems"]


@then("the job lists these skipped files:")
def step_skipped(context: Context) -> None:
    listed = [(p["path"], p["code"], p["reason"]) for p in context.job["problems"]]
    expected = [(r["path"], r["code"], r["reason"]) for r in context.table or []]
    assert listed == expected, listed
    assert all(p["is_skip"] for p in context.job["problems"])


@given('the chunker cannot cut "{path}"')
def step_chunker_fails(context: Context, path: str) -> None:
    context.chunker.failing.add(path)


@then('the job lists "{path}" as a file that could not be parsed')
def step_unparsable(context: Context, path: str) -> None:
    listed = [(p["path"], p["code"], p["is_skip"]) for p in context.job["problems"]]
    assert (path, "unparsable", True) in listed, listed


@then('the article "{path}" of "{target}" keeps its accented characters')
def step_accents(context: Context, path: str, target: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    response = context.client.get(
        f"/api/v1/libraries{LIBRARY}/article", params={"ref": ref, "path": path}
    )
    assert response.status_code == HTTPStatus.OK, response.text
    assert "enregistr\u00e9e" in response.json()["content"], response.text


@then('"{target}" still serves the previous commit')
def step_previous(context: Context, target: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    assert version_commit(context, ref) == context.commits[ref] != context.moved_to
    assert [a["path"] for a in articles_of(context, ref)] == context.served[ref]
    assert context.job["error"], context.job


@then('"{target}" has the article "{path}"')
def step_has(context: Context, target: str, path: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    assert path in [a["path"] for a in articles_of(context, ref)]


@then('the article "{path}" of "{ref}" holds "{sentence}" once and no include directive')
def step_holds_include(context: Context, path: str, ref: str, sentence: str) -> None:
    response = context.client.get(
        f"/api/v1/libraries{LIBRARY}/article", params={"ref": ref, "path": path}
    )
    assert response.status_code == HTTPStatus.OK, response.text
    content = response.json()["content"]
    assert content.count(sentence) == 1, content
    assert "[!INCLUDE" not in content, content
    assert "ms.topic" not in content, content


@then('"{target}" has no article "{path}"')
def step_has_not(context: Context, target: str, path: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    assert path not in [a["path"] for a in articles_of(context, ref)]


@then('"{target}" lists the same articles and chunks as before')
def step_same(context: Context, target: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    assert [a["path"] for a in articles_of(context, ref)] == context.served[ref]
    assert _search_all(context, ref) == context.chunks_before != []


@then('the article "{path}" of "{target}" is tagged "{first}" and "{second}"')
def step_tags(context: Context, path: str, target: str, first: str, second: str) -> None:
    ref = target.removeprefix(LIBRARY + "/")
    response = context.client.get(
        f"/api/v1/libraries{LIBRARY}/article", params={"ref": ref, "path": path}
    )
    assert sorted(response.json()["tags"]) == sorted([first, second]), response.text
