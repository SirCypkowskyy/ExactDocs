"""The GitHub App's tokens, asked of a stand-in GitHub over real HTTP."""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest

from exactdocs.ingestion.adapters.driven.github_app import (
    GitHubAppApi,
    GitHubAppGit,
    GitHubAppReader,
    read_private_key,
)
from exactdocs.ingestion.adapters.driven.github_app._instance._placed import Placed
from exactdocs.ingestion.errors import (
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppRefusedError,
    GitHubAppSuspendedError,
    GitHubUnavailableError,
    InvalidCredentialError,
    RepositoryAuthRequiredError,
)
from exactdocs.ingestion.kinds import AppStanding
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    GitHubAppAccess,
    IssuedAccess,
    PathSelection,
    RemoteRefs,
    RepositoryUrl,
    dump_credential,
    load_credential,
)
from fake_github_app import API, APP_NAME, APP_OWNER, CLIENT_ID, FakeGitHubApp, fake_github_app


@dataclass
class Time:
    at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self.at


@pytest.fixture
def time() -> Time:
    return Time()


@pytest.fixture
def github(tmp_path: Path, time: Time) -> Iterator[FakeGitHubApp]:
    with fake_github_app(None, tmp_path) as server:
        server.now = time.now
        yield server


def _noting(waited: list[float]) -> Callable[[float], Awaitable[None]]:
    async def pause(seconds: float) -> None:
        waited.append(seconds)

    return pause


@pytest.fixture
def waited() -> list[float]:
    """The waits before a call was made again."""
    return []


@pytest.fixture
async def app(
    github: FakeGitHubApp, time: Time, waited: list[float]
) -> AsyncIterator[GitHubAppReader]:
    async with httpx2.AsyncClient(trust_env=False) as client:
        yield GitHubAppReader(
            api=GitHubAppApi(
                client=client,
                api_url=github.url + API,
                client_id=CLIENT_ID,
                key=read_private_key(github.pem),
                clock=time,
                pause=_noting(waited),
            ),
            base_url=github.url,
        )


def docs(github: FakeGitHubApp, name: str = "acme/docs") -> RepositoryUrl:
    return RepositoryUrl.parse(github.clone_url(name))


async def test_a_token_reads_the_contents_of_one_repository_only(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    github.install("acme/other")  # the same installation covers it
    access = await app.connect(docs(github))
    issued = await app.issue(docs(github), access, fresh=True)

    read_only = {"contents": "read"}
    assert github.asked == [
        {"repositories": ["docs"], "permissions": read_only},
        {"repository_ids": [access.repository_id], "permissions": read_only},
    ]
    assert access == GitHubAppAccess(installation_id=7, repository_id=1000, client_id=CLIENT_ID)
    assert issued.token == AccessToken(token=github.issued[-1])
    assert len(issued.token.token) > 900  # opaque, whatever its length
    assert issued.token.token not in repr(issued)


async def test_the_apps_page_is_on_its_own_github(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    asked = await app.ask()
    assert (asked.name, asked.owner, asked.page) == (APP_NAME, APP_OWNER, github.page)

    # A link people follow: nothing but the app's page on the configured host is passed on.
    for other in ("https://evil.example/apps/x", "javascript:alert(1)", f"{github.url}@evil", 7):
        github.next.append((200, {}, {"html_url": other}))
        with pytest.raises(GitHubUnavailableError):
            await app.ask()


async def test_whether_it_is_installed_is_asked_each_time_and_takes_no_token(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    assert (await Placed.ask(app, docs(github))).standing is AppStanding.INSTALLED
    assert (await Placed.ask(app, docs(github, "acme/secret"))).standing is AppStanding.ABSENT
    assert (await Placed.ask(app, docs(github, "acme/unknown"))).standing is AppStanding.ABSENT
    github.rename("acme/docs", "acme/handbook")
    assert (await Placed.ask(app, docs(github))).standing is AppStanding.INSTALLED
    github.suspended.add(7)
    assert (await Placed.ask(app, docs(github, "acme/handbook"))).standing is AppStanding.SUSPENDED
    github.uninstall("acme/handbook")
    assert (await Placed.ask(app, docs(github, "acme/handbook"))).standing is AppStanding.ABSENT
    assert github.issued == []

    github.deleted = True
    assert (await Placed.ask(app, docs(github))).deleted


async def test_a_token_is_kept_and_replaced_before_it_expires(
    github: FakeGitHubApp, app: GitHubAppReader, time: Time
) -> None:
    access = await app.connect(docs(github))
    first = await app.issue(docs(github), access)
    time.at += timedelta(minutes=54)
    kept = await app.issue(docs(github), access)
    time.at += timedelta(minutes=2)  # four minutes left: a fetch might outlast it
    second = await app.issue(docs(github), access)

    assert kept is first
    assert second.token != first.token
    assert len(github.issued) == 2


async def test_a_read_is_confirmed_with_the_token_it_used(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    issued = await app.issue(docs(github), access)

    assert [await app.confirm(issued, access) for _ in range(80)] == [True] * 80
    assert len(github.issued) == 1  # a large import reads this often

    github.rename("acme/docs", "acme/handbook")
    assert not await app.confirm(issued, access)  # GitHub redirects the old name
    del github.moved["acme/docs"]
    assert not await app.confirm(issued, access)  # nothing has it
    github.install("acme/docs", installation=None).public = True
    assert not await app.confirm(issued, access)  # another repository has it
    github.uninstall("acme/handbook")
    assert not await app.confirm(issued, access)  # the token was revoked


async def test_a_renamed_repository_is_followed_by_its_id(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    old = docs(github)
    access = await app.connect(old)
    github.rename("acme/docs", "acme/handbook")

    issued = await app.issue(old, access, fresh=True)

    assert issued.repository.url == github.clone_url("acme/handbook")
    assert await app.connect(old) == access  # added again by its old name: the same repository


async def test_another_repository_under_the_same_name_is_refused(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    github.install("acme/docs").id = 4242

    with pytest.raises(GitHubAppNoAccessError):
        await app.issue(docs(github), access, fresh=True)


async def test_an_app_installed_again_works_without_a_change(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    github.repositories["acme/docs"].installation = 8

    issued = await app.issue(docs(github), access, fresh=True)

    assert issued.token.token == github.issued[-1]


async def test_a_library_is_followed_by_its_id_when_its_old_name_is_another_repository_s(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    github.rename("acme/docs", "acme/handbook")
    github.install("acme/docs", installation=None).id = 4242

    by_name = await Placed.ask(app, docs(github))
    by_id = await Placed.ask(app, docs(github), access.repository_id)
    assert (by_name.standing, by_id.standing) == (AppStanding.ABSENT, AppStanding.INSTALLED)

    github.repositories["acme/handbook"].installation = 8  # and installed again
    issued = await app.issue(docs(github), access, fresh=True)
    assert issued.repository.owner_and_name == ("acme", "handbook")


async def test_the_three_failures_are_told_apart(
    github: FakeGitHubApp, app: GitHubAppReader, waited: list[float]
) -> None:
    with pytest.raises(GitHubAppNoAccessError) as missing:
        await app.connect(docs(github, "acme/secret"))
    github.next.append((403, {}, {"message": "This installation has been suspended"}))
    with pytest.raises(GitHubAppNoAccessError):
        await app.connect(docs(github))
    github.next.append((401, {}, {"message": "Bad credentials"}))
    with pytest.raises(GitHubAppRefusedError) as refused:
        await app.connect(docs(github))
    assert waited == []  # neither is tried again

    calls = len(github.calls)
    github.next.extend([(502, {}, {})] * 2)
    with pytest.raises(GitHubUnavailableError) as down:
        await app.connect(docs(github))
    assert len(github.calls) == calls + 2
    assert waited == [1.0]
    codes = [failed.value.code for failed in (missing, refused, down)]
    assert codes == ["github_app_no_access", "github_app_refused", "github_unavailable"]


async def test_a_suspended_app_is_told_from_one_that_is_not_installed(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    github.suspended.add(7)

    for ask in (app.connect(docs(github)), app.issue(docs(github), access, fresh=True)):
        with pytest.raises(GitHubAppSuspendedError, match="unsuspend it there"):
            await ask

    github.suspended.clear()
    assert (await app.issue(docs(github), access, fresh=True)).repository == docs(github)


async def test_a_deleted_app_is_told_from_one_that_is_not_installed(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    access = await app.connect(docs(github))
    github.deleted = True

    for ask in (
        app.connect(docs(github)),
        app.issue(docs(github), access, fresh=True),
        app.ask(),
    ):
        with pytest.raises(GitHubAppGoneError):
            await ask

    # Whether the app exists could not be asked: what GitHub said of the repository still counts.
    github.deleted = False
    github.next.extend([(404, {}, {}), (502, {}, {}), (502, {}, {})])
    with pytest.raises(GitHubAppNoAccessError):
        await app.connect(docs(github))


async def test_a_short_outage_is_sat_out(github: FakeGitHubApp, app: GitHubAppReader) -> None:
    github.next.append((503, {}, {}))

    assert (await app.connect(docs(github))).repository_id == 1000


@pytest.mark.parametrize(
    ("status", "headers", "waits"),
    [
        (403, {"Retry-After": "3"}, [3.0]),
        (429, {"Retry-After": "60"}, []),
        (403, {"X-RateLimit-Remaining": "0"}, []),
    ],
)
async def test_a_rate_limit_is_waited_out_only_when_it_is_short(
    github: FakeGitHubApp,
    app: GitHubAppReader,
    waited: list[float],
    status: int,
    headers: dict[str, str],
    waits: list[float],
) -> None:
    github.next.extend([(status, headers, {})] * 2)

    with pytest.raises(GitHubUnavailableError):
        await app.connect(docs(github))

    assert waited == waits


async def test_an_unreachable_github_is_unavailable(
    github: FakeGitHubApp, app: GitHubAppReader, waited: list[float]
) -> None:
    async with httpx2.AsyncClient(trust_env=False) as client:
        api = GitHubAppApi(
            client=client,
            api_url="http://127.0.0.1:1",
            client_id=CLIENT_ID,
            key=app.api.key,
            clock=app.api.clock,
            pause=app.api.pause,
        )
        with pytest.raises(GitHubUnavailableError):
            await GitHubAppReader(api=api, base_url=github.url).connect(docs(github))
    assert waited == [1.0]


@pytest.mark.parametrize(
    "change",
    [
        {"repositories": None},
        {"repositories": []},
        {"repositories": [{"id": 1, "full_name": "acme/a"}, {"id": 2, "full_name": "acme/b"}]},
        {"repositories": [{"full_name": "acme/docs"}]},
        {"expires_at": "soon"},
        {"expires_at": "2026-12-30T12:00:00"},
        {"token": None},
    ],
)
async def test_an_answer_that_does_not_name_one_repository_is_not_used(
    github: FakeGitHubApp, app: GitHubAppReader, change: dict[str, object]
) -> None:
    whole = {
        "token": "ghs_x",
        "expires_at": "2099-01-01T00:00:00Z",
        "repositories": [{"id": 1000, "full_name": "acme/docs"}],
    }
    github.next.extend([(200, {}, {"id": 7}), (201, {}, whole | change)])

    with pytest.raises(GitHubUnavailableError):
        await app.connect(docs(github))


async def test_the_apps_proof_never_follows_a_redirect_to_another_host(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    github.next.append((301, {"Location": "http://127.0.0.1:1/repositories/1/installation"}, {}))

    with pytest.raises(GitHubUnavailableError):
        await app.connect(docs(github))

    assert len(github.calls) == 1


async def test_only_repositories_on_the_apps_host_are_read(
    github: FakeGitHubApp, app: GitHubAppReader
) -> None:
    for url in (
        "https://github.com/acme/docs",
        "http://127.0.0.1:1/acme/docs.git",
        "git@github.com:acme/docs.git",
        "file:///srv/acme/docs",
    ):
        with pytest.raises(InvalidCredentialError):
            await app.connect(RepositoryUrl.parse(url))
    assert github.calls == []

    over_ssh = await app.connect(RepositoryUrl.parse("git@127.0.0.1:acme/docs.git"))
    issued = await app.issue(RepositoryUrl.parse("git@127.0.0.1:acme/docs.git"), over_ssh)
    assert issued.repository.url == github.clone_url("acme/docs")  # read over http(s)


def test_the_key_is_read_from_one_line_and_a_wrong_one_is_not_repeated(
    github: FakeGitHubApp,
) -> None:
    assert read_private_key(github.pem.replace("\n", "\\n")).is_private
    public = github.key.as_pem(private=False).decode()
    broken = github.pem.replace("M", "!")
    for wrong in ("", "s3cr3t", public, broken):
        with pytest.raises(ValueError, match="not an RSA private key") as failed:
            read_private_key(wrong)
        assert "s3cr3t" not in str(failed.value)
        assert failed.value.__cause__ is None


def test_what_a_library_stores_holds_no_secret() -> None:
    access = GitHubAppAccess(installation_id=7, repository_id=1000)
    stored = dump_credential("/acme/docs", "https://github.com", access)

    assert load_credential("/acme/docs", "https://github.com", stored) == access
    assert "token" not in stored


class RefusingGit:
    """Git whose host refuses the first ``refusals`` tokens."""

    def __init__(self, refusals: int) -> None:
        self.refusals = refusals
        self.seen: list[tuple[str, Credential | None]] = []
        self.open: list[str] = []

    def _use(self, repository: RepositoryUrl, credential: Credential | None) -> None:
        self.seen.append((repository.url, credential))
        if len(self.seen) <= self.refusals:
            raise RepositoryAuthRequiredError

    async def list_refs(
        self, repository: RepositoryUrl, *patterns: str, credential: Credential | None = None
    ) -> RemoteRefs:
        del patterns
        self._use(repository, credential)
        return RemoteRefs(default_branch="main")

    @asynccontextmanager
    async def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs: object = (),
        credential: Credential | None = None,
    ) -> AsyncGenerator[Path]:
        del commit_sha, selection, refs
        self._use(repository, credential)
        self.open.append(repository.url)
        try:
            yield Path(f"folder{len(self.open)}")
        finally:
            self.open.remove(repository.url)


class CountingApp:
    """Issues ``t1``, ``t2``...; the repository is at ``moves`` in turn, then stays."""

    def __init__(self, *moves: str) -> None:
        self.count = 1
        self.asked = 0
        self.moves = moves

    async def issue(
        self, repository: RepositoryUrl, access: GitHubAppAccess, *, fresh: bool = False
    ) -> IssuedAccess:
        del access
        self.count += fresh
        at = self.moves[min(self.count, len(self.moves)) - 1] if self.moves else repository.url
        return IssuedAccess(
            repository=RepositoryUrl.parse(at),
            token=AccessToken(token=f"t{self.count}"),
            expires_at=datetime.max.replace(tzinfo=UTC),
            client_id=CLIENT_ID,
            installation_id=7,
        )

    async def confirm(self, issued: IssuedAccess, access: GitHubAppAccess) -> bool:
        del access
        self.asked += 1
        at = self.moves[min(self.asked, len(self.moves) - 1)] if self.moves else None
        return at is None or issued.repository.url == at


ACCESS = GitHubAppAccess(installation_id=7, repository_id=1000)
URL = RepositoryUrl.parse("https://github.com/acme/docs")


async def test_a_refused_token_is_replaced_once() -> None:
    once, twice = RefusingGit(1), RefusingGit(2)

    await GitHubAppGit(git=once, app=CountingApp()).list_refs(URL, credential=ACCESS)  # ty: ignore[invalid-argument-type]
    with pytest.raises(RepositoryAuthRequiredError):
        await GitHubAppGit(git=twice, app=CountingApp()).list_refs(URL, credential=ACCESS)  # ty: ignore[invalid-argument-type]

    tokens = [(URL.url, AccessToken(token="t1")), (URL.url, AccessToken(token="t2"))]
    assert once.seen == twice.seen == tokens


async def test_what_happens_inside_a_fetch_is_not_tried_again() -> None:
    inner = RefusingGit(0)
    git = GitHubAppGit(git=inner, app=CountingApp())  # ty: ignore[invalid-argument-type]

    with pytest.raises(RepositoryAuthRequiredError):
        async with git.fetch(URL, "a" * 40, PathSelection(), credential=ACCESS):
            raise RepositoryAuthRequiredError

    assert len(inner.seen) == 1


async def test_a_read_counts_only_when_the_repository_is_still_there() -> None:
    old, new = "https://github.com/acme/docs", "https://github.com/acme/handbook"
    inner = RefusingGit(0)
    git = GitHubAppGit(git=inner, app=CountingApp(old, new))  # ty: ignore[invalid-argument-type]

    async with git.fetch(URL, "a" * 40, PathSelection(), credential=ACCESS) as folder:
        assert folder == Path("folder1")
        assert inner.open == [new]  # the wrong one was closed first

    assert [url for url, _ in inner.seen] == [old, new]


async def test_a_repository_that_keeps_moving_is_tried_later() -> None:
    names = [f"https://github.com/acme/{name}" for name in ("a", "b", "c")]
    git = GitHubAppGit(git=RefusingGit(0), app=CountingApp(*names))  # ty: ignore[invalid-argument-type]

    with pytest.raises(GitHubUnavailableError):
        await git.list_refs(URL, credential=ACCESS)


async def test_another_credential_passes_unchanged() -> None:
    inner, token = RefusingGit(0), AccessToken(token="mine")
    git = GitHubAppGit(git=inner, app=CountingApp())  # ty: ignore[invalid-argument-type]

    await git.list_refs(URL, credential=token)
    await git.list_refs(URL)

    assert inner.seen == [(URL.url, token), (URL.url, None)]
