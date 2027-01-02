"""Replacing a library's credential while somebody else removes the library."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import cast

import pytest

from exactdocs.ingestion.adapters.driven.memory import (
    InMemoryCredentialVault,
    InMemoryJobRepository,
    InMemoryLibrarySources,
    NoIndex,
)
from exactdocs.ingestion.dtos import (
    AccessTokenIn,
    AddVersionCommand,
    RemoveLibraryCommand,
    ReplaceCredentialCommand,
)
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    ImportSource,
    PathSelection,
    RemoteRef,
    RemoteRefs,
    Removed,
    RepositoryUrl,
)
from exactdocs.ingestion.module import IngestionModule, SecretStores
from exactdocs.ingestion.ports.driven import (
    GitHubApp,
    GitRemote,
    LibraryIds,
    NewLibraries,
    Removals,
)
from exactdocs.ingestion.use_cases import ReplaceCredentialUseCase, TagLocks
from exactdocs_kernel import NotFoundError, SystemClock
from library_access import FakeAccess

LIBRARY = "/acme/orders"


def _from(name: str) -> ImportSource:
    url = RepositoryUrl.parse(f"https://git.example.com/acme/{name}.git")
    return ImportSource(url=url, selection=PathSelection())


def _nothing() -> None: ...


async def _run(job: object, progress: object, /) -> None: ...


@dataclass
class _Remote:
    """Lets something happen while the repository is read."""

    meanwhile: Callable[[], object] = _nothing
    read: list[Credential | None] = field(default_factory=list)

    async def list_refs(
        self, repository: RepositoryUrl, *patterns: str, credential: Credential | None = None
    ) -> RemoteRefs:
        del repository, patterns
        self.read.append(credential)
        self.meanwhile()
        return RemoteRefs(
            default_branch="main", refs=(RemoteRef(name="refs/heads/main", sha="a" * 40),)
        )


async def _replace(
    sources: InMemoryLibrarySources, remote: _Remote, vault: InMemoryCredentialVault
) -> None:
    replace = ReplaceCredentialUseCase(
        remote=cast("GitRemote", remote),
        sources=sources,
        vault=vault,
        github_app=cast("GitHubApp", None),
        access=FakeAccess(role="creator"),
        locks=TagLocks(),
    )
    new = AccessTokenIn(kind="token", token="new")
    try:
        await replace(ReplaceCredentialCommand(library=LIBRARY, credential=new))
    finally:
        assert remote.read == [AccessToken(token="new")]


def _orders() -> InMemoryLibrarySources:
    return InMemoryLibrarySources(sources={LIBRARY: _from("orders")})


async def test_a_credential_is_stored_for_the_library_it_was_tried_for() -> None:
    vault = InMemoryCredentialVault()
    await _replace(_orders(), _Remote(), vault)
    assert vault.credentials == {LIBRARY: AccessToken(token="new")}


async def test_a_library_removed_meanwhile_gets_no_credential() -> None:
    sources, vault = _orders(), InMemoryCredentialVault()
    with pytest.raises(NotFoundError):
        await _replace(sources, _Remote(meanwhile=sources.sources.clear), vault)
    assert vault.credentials == {}


async def test_a_library_made_anew_from_another_repository_keeps_its_own_credential() -> None:
    sources, vault = _orders(), InMemoryCredentialVault()

    def make_anew() -> None:
        sources.sources[LIBRARY] = _from("other")
        vault.credentials[LIBRARY] = AccessToken(token="its own")

    with pytest.raises(NotFoundError):
        await _replace(sources, _Remote(meanwhile=make_anew), vault)
    assert vault.credentials == {LIBRARY: AccessToken(token="its own")}


@dataclass
class _Removals:
    """Notes what was removed."""

    removed: list[str] = field(default_factory=list)

    async def remove_library(self, library: str) -> Removed:
        self.removed.append(library)
        return Removed(library=library, ref=None, manifest_ids=(), default_ref=None)


@pytest.mark.parametrize("what", ["removal", "replacement", "version"])
async def test_a_removal_and_a_new_credential_take_turns(what: str) -> None:
    locks, removals, vault = TagLocks(), _Removals(), InMemoryCredentialVault()
    module = IngestionModule.build(
        jobs=InMemoryJobRepository(),
        clock=SystemClock(),
        remote=cast("GitRemote", _Remote()),
        library_ids=cast("LibraryIds", None),
        libraries=cast("NewLibraries", None),
        sources=_orders(),
        secrets=SecretStores(vault=vault),
        removals=cast("Removals", removals),
        index=NoIndex(),
        settings_locks=locks,
        handlers={JobKind.IMPORT: _run},
        access=FakeAccess(role="creator"),
    )
    new = AccessTokenIn(kind="token", token="new")

    async def act() -> None:
        if what == "removal":
            await module.remove_library(RemoveLibraryCommand(library=LIBRARY))
        elif what == "replacement":
            await module.replace_credential(
                ReplaceCredentialCommand(library=LIBRARY, credential=new)
            )
        else:
            await module.add_version(AddVersionCommand(library=LIBRARY, ref="main", credential=new))

    async with locks.of(LIBRARY):
        acting = asyncio.create_task(act())
        for _ in range(50):
            await asyncio.sleep(0)
        assert not acting.done()
        assert (removals.removed, vault.credentials) == ([], {})
    await acting
    assert bool(removals.removed) != bool(vault.credentials)
