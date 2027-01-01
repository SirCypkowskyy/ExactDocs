"""Replacing a library's credential while somebody else removes the library."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import cast

import pytest

from exactdocs.ingestion.adapters.driven.memory import (
    InMemoryCredentialVault,
    InMemoryLibrarySources,
)
from exactdocs.ingestion.dtos import AccessTokenIn, ReplaceCredentialCommand
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    ImportSource,
    PathSelection,
    RemoteRefs,
    RepositoryUrl,
)
from exactdocs.ingestion.ports.driven import GitHubApp, GitRemote
from exactdocs.ingestion.use_cases import ReplaceCredentialUseCase
from exactdocs_kernel import NotFoundError
from library_access import FakeAccess

LIBRARY = "/acme/orders"


def _from(name: str) -> ImportSource:
    url = RepositoryUrl.parse(f"https://git.example.com/acme/{name}.git")
    return ImportSource(url=url, selection=PathSelection())


def _nothing() -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class _Vault(InMemoryCredentialVault):
    """Lets something happen right before it stores."""

    meanwhile: Callable[[], object] = _nothing

    async def save(self, library: str, scope: str, credential: Credential) -> None:
        self.meanwhile()
        await InMemoryCredentialVault.save(self, library, scope, credential)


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
        return RemoteRefs(default_branch="main", refs=())


async def _replace(sources: InMemoryLibrarySources, remote: _Remote, vault: _Vault) -> None:
    replace = ReplaceCredentialUseCase(
        remote=cast("GitRemote", remote),
        sources=sources,
        vault=vault,
        github_app=cast("GitHubApp", None),
        access=FakeAccess(role="creator"),
    )
    new = AccessTokenIn(kind="token", token="new")
    await replace(ReplaceCredentialCommand(library=LIBRARY, credential=new))
    assert remote.read == [AccessToken(token="new")]


async def test_a_credential_is_stored_for_the_library_it_was_tried_for() -> None:
    vault = _Vault()
    await _replace(InMemoryLibrarySources(sources={LIBRARY: _from("orders")}), _Remote(), vault)
    assert vault.credentials == {LIBRARY: AccessToken(token="new")}


@pytest.mark.parametrize("moment", ["read", "stored"])
async def test_a_library_removed_meanwhile_leaves_no_credential(moment: str) -> None:
    sources = InMemoryLibrarySources(sources={LIBRARY: _from("orders")})

    def remove() -> None:
        sources.sources.clear()

    remote = _Remote(meanwhile=remove if moment == "read" else _nothing)
    vault = _Vault(meanwhile=remove if moment == "stored" else _nothing)
    with pytest.raises(NotFoundError):
        await _replace(sources, remote, vault)
    assert vault.credentials == {}


async def test_a_library_made_anew_from_another_repository_keeps_its_own_credential() -> None:
    sources, vault = InMemoryLibrarySources(sources={LIBRARY: _from("orders")}), _Vault()

    def make_anew() -> None:
        sources.sources[LIBRARY] = _from("other")
        vault.credentials[LIBRARY] = AccessToken(token="its own")

    with pytest.raises(NotFoundError):
        await _replace(sources, _Remote(meanwhile=make_anew), vault)
    assert vault.credentials == {LIBRARY: AccessToken(token="its own")}
