from datetime import UTC, datetime
from enum import StrEnum

import pytest

from exactdocs.bootstrap.bridges import (
    CatalogActiveManifests,
    CatalogArticleSuggestions,
    CatalogDefaultVersions,
    CatalogImportedTags,
    CatalogLibraries,
    CatalogLibraryIds,
    CatalogLibrarySettings,
    CatalogLibrarySources,
    CatalogLibraryVersions,
    CatalogSearchableVersions,
    CatalogStoredArticles,
    CatalogVersionCopier,
    IdentitySearchers,
)
from exactdocs.catalog.adapters.driven.memory import (
    InMemoryImportedTags,
    InMemoryLibraryRepository,
    InMemoryManifestCopier,
    InMemoryManifestRepository,
    InMemoryStoredArticles,
)
from exactdocs.catalog.dtos import (
    ActivateManifestCommand,
    ArticleIn,
    GetArticleQuery,
    GetLibraryQuery,
    GetManifestStatesQuery,
    ManifestStates,
    StoreManifestCommand,
)
from exactdocs.catalog.models import Access as CatalogAccess
from exactdocs.catalog.models import (
    HostKind,
    Library,
    LibraryId,
    RefKind,
    TagOrigin,
    Version,
    VersionOrigin,
    VersionRef,
)
from exactdocs.catalog.module import CatalogModule
from exactdocs.identity.dtos import AccountMemberships, MembershipsQuery
from exactdocs.identity.models import LibraryRole, Role
from exactdocs.ingestion.constants import PARSER_VERSION
from exactdocs.ingestion.errors import StoredTextOutdatedError
from exactdocs.ingestion.models import Access as IngestionAccess
from exactdocs.ingestion.models import (
    ChunkingConfig,
    CopiedArticle,
    ImportedRef,
    ImportedTags,
    PathSelection,
    ProposedId,
    StoredArticle,
    StoredArticleTags,
    StoredTags,
    TagRule,
)
from exactdocs.ingestion.models import RefKind as IngestionRefKind
from exactdocs.ingestion.models import VersionOrigin as IngestionOrigin
from exactdocs.retrieval.kinds import AccountRole
from exactdocs.retrieval.models import Access as RetrievalAccess
from exactdocs.retrieval.models import DocTarget, KnownVersions, ManifestStatus, SourceHost
from exactdocs_kernel import MAX_LIMIT

PAYMENTS = Library(
    id=LibraryId("/acme/payments"),
    title="Payments",
    source_url="https://github.com/acme/payments",
    host=HostKind.GITHUB,
    versions=frozenset(
        {
            Version(
                ref=VersionRef("v1.4.0"),
                kind=RefKind.TAG,
                commit_sha="a" * 40,
                imported_at=datetime(2026, 11, 4, tzinfo=UTC),
            ),
            Version(
                ref=VersionRef("abc1234"),
                kind=RefKind.COMMIT,
                commit_sha="abc1234" + "0" * 33,
                imported_at=datetime(2026, 11, 4, tzinfo=UTC),
            ),
        }
    ),
)
_LIBRARIES = InMemoryLibraryRepository.of([PAYMENTS])
CATALOG = CatalogModule.build(
    repository=_LIBRARIES,
    manifests=(written := InMemoryManifestRepository(libraries=_LIBRARIES)),
    imported_tags=InMemoryImportedTags(repository=written),
    copier=InMemoryManifestCopier(repository=written),
    stored_articles=InMemoryStoredArticles(repository=written),
)
ACTIVE = CatalogActiveManifests(
    get_active_manifest=CATALOG.get_active_manifest, get_manifest_states=CATALOG.get_manifest_states
)


_TAKEN = InMemoryLibraryRepository.of([PAYMENTS])
LIBRARY_IDS = CatalogLibraryIds(
    get_library=CatalogModule.build(
        repository=_TAKEN,
        manifests=(written := InMemoryManifestRepository(libraries=_TAKEN)),
        imported_tags=InMemoryImportedTags(repository=written),
        copier=InMemoryManifestCopier(repository=written),
        stored_articles=InMemoryStoredArticles(repository=written),
    ).get_library
)


@pytest.mark.parametrize(
    ("library", "taken"),
    [("/acme/payments", True), ("/Acme/Payments", True), ("/acme/ledger", False)],
)
async def test_a_library_id_is_taken_when_the_catalog_has_it(library: str, taken: bool) -> None:
    assert await LIBRARY_IDS.is_taken(ProposedId(library)) is taken


async def _store(commit: str) -> str:
    stored = await CATALOG.store_manifest(
        StoreManifestCommand(
            library="/acme/payments",
            ref="v1.4.0",
            kind=RefKind.TAG,
            commit_sha=commit * 40,
            articles=[
                ArticleIn(path="a.md", blob_sha="1" * 40, content_version=1, title="A", content="a")
            ],
        )
    )
    return stored.manifest_id


async def test_manifest_statuses_follow_the_catalog_and_unknown_ids_are_left_out() -> None:
    first, second = await _store("a"), await _store("b")
    target = DocTarget(library="/acme/payments", version="v1.4.0")
    assert await ACTIVE.statuses([first, second, "nope"]) == {
        first: ManifestStatus.PENDING,
        second: ManifestStatus.PENDING,
    }
    assert await ACTIVE.active_id(target) is None

    await CATALOG.activate_manifest(ActivateManifestCommand(manifest_id=first))
    assert await ACTIVE.active_id(target) == first

    await CATALOG.activate_manifest(ActivateManifestCommand(manifest_id=second))
    assert await ACTIVE.active_id(target) == second
    assert await ACTIVE.statuses([first, second]) == {
        first: ManifestStatus.SUPERSEDED,
        second: ManifestStatus.ACTIVE,
    }


async def test_a_version_the_catalog_does_not_have_has_no_active_manifest() -> None:
    assert await ACTIVE.active_id(DocTarget(library="/acme/payments", version="nope")) is None


async def test_a_state_the_catalog_adds_later_maps_to_other_so_it_is_kept() -> None:
    async def newer_catalog(query: GetManifestStatesQuery) -> ManifestStates:
        assert query.manifest_ids
        states = {"m1": "failed", "m2": "active"}  # "failed" does not exist yet
        return ManifestStates.model_construct(states=states)

    bridge = CatalogActiveManifests(
        get_active_manifest=CATALOG.get_active_manifest, get_manifest_states=newer_catalog
    )

    assert await bridge.statuses(["m1", "m2"]) == {
        "m1": ManifestStatus.OTHER,
        "m2": ManifestStatus.ACTIVE,
    }


SEARCHABLE = CatalogSearchableVersions(
    get_library=CATALOG.get_library, get_active_manifest=CATALOG.get_active_manifest
)


async def test_a_searchable_version_needs_an_active_manifest_and_names_its_source() -> None:
    assert await SEARCHABLE.find("/acme/payments", "abc1234") is None  # no active manifest

    manifest_id = await _store("c")
    await CATALOG.activate_manifest(ActivateManifestCommand(manifest_id=manifest_id))

    found = await SEARCHABLE.find("/Acme/Payments", "v1.4.0")
    assert found is not None
    assert (found.library, found.version, found.manifest_id) == (
        "/acme/payments",
        "v1.4.0",
        manifest_id,
    )
    assert (found.commit_sha, found.host) == ("c" * 40, SourceHost.GITHUB)
    assert found.repository_url == "https://github.com/acme/payments"
    assert await SEARCHABLE.find("/acme/payments", None) == found  # the default version
    assert await SEARCHABLE.find("/acme/payments", "abc12340") is None  # not an exact ref
    assert await SEARCHABLE.find("/vuejs/docs", None) is None
    assert await SEARCHABLE.find("/acme/payments", "v 1") is None  # not a ref at all


def _starlette() -> CatalogModule:
    """A catalog with Starlette's tags `0.27.0` (older) and `1.10.0`: no `v` (#605)."""
    versions = [("0.27.0", 3), ("1.10.0", 1), ("main", 1)]
    repository = InMemoryLibraryRepository.of(
        [
            Library(
                id=LibraryId("/encode/starlette"),
                title="Starlette",
                source_url="https://github.com/encode/starlette",
                host=HostKind.GITHUB,
                default_branch=VersionRef("main"),
                versions=frozenset(
                    Version(
                        ref=VersionRef(ref),
                        kind=RefKind.BRANCH if ref == "main" else RefKind.TAG,
                        commit_sha=str(days) * 40,
                        imported_at=datetime(2026, 11, 10 - days, tzinfo=UTC),
                    )
                    for ref, days in versions
                ),
            )
        ]
    )
    manifests = InMemoryManifestRepository(libraries=repository)
    return CatalogModule.build(
        repository=repository,
        manifests=manifests,
        imported_tags=InMemoryImportedTags(repository=manifests),
        copier=InMemoryManifestCopier(repository=manifests),
        stored_articles=InMemoryStoredArticles(repository=manifests),
    )


async def test_a_librarys_versions_come_newest_first_with_the_default() -> None:
    known = CatalogLibraryVersions(get_library=_starlette().get_library)

    assert await known.of("/Encode/Starlette") == KnownVersions(
        versions=("1.10.0", "main", "0.27.0"), default="1.10.0"
    )
    assert await known.of("/encode/other") is None
    assert await known.of("not an id") is None


async def test_the_exact_version_is_still_the_only_searchable_one() -> None:
    catalog = _starlette()
    searchable = CatalogSearchableVersions(
        get_library=catalog.get_library, get_active_manifest=catalog.get_active_manifest
    )

    assert await searchable.find("/encode/starlette", "v1.10.0") is None  # retrieval respells


async def test_close_paths_come_from_the_exact_version_only() -> None:
    catalog = _starlette()
    stored = await catalog.store_manifest(
        StoreManifestCommand(
            library="/encode/starlette",
            ref="1.10.0",
            kind=RefKind.TAG,
            commit_sha="1" * 40,
            articles=[
                ArticleIn(
                    path="docs/routing.md",
                    blob_sha="2" * 40,
                    content_version=1,
                    title="R",
                    content="r",
                )
            ],
        )
    )
    await catalog.activate_manifest(ActivateManifestCommand(manifest_id=stored.manifest_id))
    suggestions = CatalogArticleSuggestions(get_article=catalog.get_article)

    exact = DocTarget(library="/encode/starlette", version="1.10.0")
    respelled = DocTarget(library="/encode/starlette", version="v1.10.0")
    assert await suggestions.close_to(exact, "docs/routes.md") == ("docs/routing.md",)
    assert await suggestions.close_to(respelled, "docs/routes.md") == ()


async def test_the_library_bridge_reads_every_page_and_skips_libraries_without_a_version() -> None:
    many = [
        Library(
            id=LibraryId(f"/acme/lib-{i:03d}"),
            title=f"Lib {i}",
            source_url="https://github.com/acme/x",
            host=HostKind.GITHUB,
            versions=PAYMENTS.versions if i else frozenset(),
        )
        for i in range(MAX_LIMIT + 5)
    ]
    repository = InMemoryLibraryRepository.of(many)
    catalog = CatalogModule.build(
        repository=repository,
        manifests=(written := InMemoryManifestRepository(libraries=repository)),
        imported_tags=InMemoryImportedTags(repository=written),
        copier=InMemoryManifestCopier(repository=written),
        stored_articles=InMemoryStoredArticles(repository=written),
    )

    found = await CatalogLibraries(
        list_libraries=catalog.list_libraries, get_library=catalog.get_library
    ).all()

    assert len(found) == MAX_LIMIT + 4  # lib-000 has no version
    assert found[0].id == "/acme/lib-001"
    assert (found[0].title, found[0].default_version) == ("Lib 1", "v1.4.0")
    assert found[0].version_count == len(PAYMENTS.versions)


@pytest.mark.parametrize(
    ("asked", "found"),
    [("/acme/payments", "/acme/payments"), ("/ACME/Payments", "/acme/payments"), ("/acme/x", None)],
)
async def test_the_library_bridge_spells_an_id_as_the_catalog_does(
    asked: str, found: str | None
) -> None:
    repository = InMemoryLibraryRepository.of([PAYMENTS])
    catalog = CatalogModule.build(
        repository=repository,
        manifests=(written := InMemoryManifestRepository(libraries=repository)),
        imported_tags=InMemoryImportedTags(repository=written),
        copier=InMemoryManifestCopier(repository=written),
        stored_articles=InMemoryStoredArticles(repository=written),
    )
    libraries = CatalogLibraries(
        list_libraries=catalog.list_libraries, get_library=catalog.get_library
    )

    assert await libraries.canonical_id(asked) == found


async def test_default_versions_come_in_one_call_with_active_manifests_only() -> None:
    other = Library(
        id=LibraryId("/acme/other"),
        title="Other",
        source_url="https://gitlab.com/acme/other",
        host=HostKind.GITLAB,
        versions=PAYMENTS.versions,
    )
    repository = InMemoryLibraryRepository.of([PAYMENTS, other])
    catalog = CatalogModule.build(
        repository=repository,
        manifests=(written := InMemoryManifestRepository(libraries=repository)),
        imported_tags=InMemoryImportedTags(repository=written),
        copier=InMemoryManifestCopier(repository=written),
        stored_articles=InMemoryStoredArticles(repository=written),
    )
    stored = await catalog.store_manifest(
        StoreManifestCommand(
            library="/acme/other",
            ref="v1.4.0",
            kind=RefKind.TAG,
            commit_sha="d" * 40,
            articles=[
                ArticleIn(
                    path="a.md",
                    blob_sha="e" * 40,
                    content_version=1,
                    title="A",
                    tags=[],
                    front_matter={},
                    content="x",
                )
            ],
        )
    )
    await catalog.activate_manifest(ActivateManifestCommand(manifest_id=stored.manifest_id))

    found = await CatalogDefaultVersions(
        list_default_manifests=catalog.list_default_manifests
    ).all()

    # /acme/payments has a default version (v1.4.0) but nothing active: it is left out.
    assert [(v.library, v.version, v.manifest_id) for v in found] == [
        ("/acme/other", "v1.4.0", stored.manifest_id)
    ]
    assert (found[0].commit_sha, found[0].host) == ("d" * 40, SourceHost.GITLAB)
    assert found[0].repository_url == "https://gitlab.com/acme/other"


async def test_library_sources_report_each_versions_origin_and_the_pinned_default() -> None:
    at = datetime(2026, 11, 4, tzinfo=UTC)
    library = Library(
        id=LibraryId("/acme/ledger"),
        title="Ledger",
        source_url="https://github.com/acme/ledger",
        host=HostKind.GITHUB,
        versions=frozenset(
            {
                Version(
                    ref=VersionRef(ref),
                    kind=RefKind.TAG,
                    commit_sha=sha * 40,
                    imported_at=at,
                    origin=VersionOrigin.AUTO,
                )
                for ref, sha in (("v1.3.0", "a"), ("v1.4.0", "b"))
            }
        ),
        pinned_version=VersionRef("v1.3.0"),
    )
    repository = InMemoryLibraryRepository.of([library])
    catalog = CatalogModule.build(
        repository=repository,
        manifests=(written := InMemoryManifestRepository(libraries=repository)),
        imported_tags=InMemoryImportedTags(repository=written),
        copier=InMemoryManifestCopier(repository=written),
        stored_articles=InMemoryStoredArticles(repository=written),
    )
    sources = CatalogLibrarySources(
        get_library=catalog.get_library, list_renames=catalog.list_renames
    )

    found = sorted(await sources.imported_versions("/acme/ledger"), key=lambda v: v.ref)

    assert found == [
        ImportedRef(
            ref="v1.3.0",
            kind=IngestionRefKind.TAG,
            commit_sha="a" * 40,
            origin=IngestionOrigin.AUTO,
            pinned=True,
        ),
        ImportedRef(
            ref="v1.4.0",
            kind=IngestionRefKind.TAG,
            commit_sha="b" * 40,
            origin=IngestionOrigin.AUTO,
            pinned=False,
        ),
    ]


def _tagging_catalog() -> CatalogModule:
    libraries = InMemoryLibraryRepository.of([PAYMENTS])
    manifests = InMemoryManifestRepository(libraries=libraries)
    return CatalogModule.build(
        repository=libraries,
        manifests=manifests,
        imported_tags=InMemoryImportedTags(repository=manifests),
        copier=InMemoryManifestCopier(repository=manifests),
        stored_articles=InMemoryStoredArticles(repository=manifests),
    )


async def test_imported_tags_are_read_and_written_through_the_catalog() -> None:
    catalog = _tagging_catalog()
    bridge = CatalogImportedTags(
        get_version_tags=catalog.get_version_tags, set_imported_tags_of=catalog.set_imported_tags
    )
    stored = await catalog.store_manifest(
        StoreManifestCommand(
            library="/acme/payments",
            ref="v1.4.0",
            kind=RefKind.TAG,
            commit_sha="a" * 40,
            articles=[
                ArticleIn(
                    path="a.md",
                    blob_sha="1" * 40,
                    content_version=1,
                    title="A",
                    tags=["x"],
                    front_matter={"tags": ["x"]},
                    content="a",
                )
            ],
        )
    )
    assert await bridge.stored_tags("/acme/payments", "v1.4.0") is None  # nothing active yet
    await catalog.activate_manifest(ActivateManifestCommand(manifest_id=stored.manifest_id))

    found = await bridge.stored_tags("/acme/payments", "v1.4.0")
    written = await bridge.set_imported_tags(
        stored.manifest_id,
        {"a.md": ImportedTags(tags=("api", "x"), front_matter=("x",), rules=("api",))},
    )
    read = await catalog.get_article(
        GetArticleQuery(library="/acme/payments", ref="v1.4.0", path="a.md")
    )

    assert found == StoredTags(
        manifest_id=stored.manifest_id,
        articles=(StoredArticleTags(path="a.md", front_matter={"tags": ["x"]}, tags=("x",)),),
    )
    assert written == {"a.md": ("api", "x")}
    assert [(o.tag, o.origins) for o in read.tag_origins] == [
        ("api", [TagOrigin.PATH_RULE]),
        ("x", [TagOrigin.FRONT_MATTER]),
    ]
    assert await bridge.stored_tags("/acme/payments", "nope") is None
    assert await bridge.stored_tags("/acme/nope", "v1.4.0") is None


async def test_settings_are_stored_on_the_catalog_library() -> None:
    catalog = _tagging_catalog()
    bridge = CatalogLibrarySettings(set_library_settings=catalog.set_library_settings)

    await bridge.save(
        "/acme/payments",
        PathSelection.of(["docs/"], ["docs/old/"]),
        TagRule.many([("docs/api/**", "api")]),
        ChunkingConfig(split_depth=2, min_chars=10, max_chars=900),
    )

    settings = (await catalog.get_library(GetLibraryQuery(id="/acme/payments"))).settings
    assert (settings.include_paths, settings.exclude_paths) == (["docs/"], ["docs/old/"])
    assert [(r.pattern, r.tag) for r in settings.tag_rules] == [("docs/api/**", "api")]
    assert settings.chunking.model_dump() == {
        "split_level": 2,
        "min_chars": 10,
        "max_chars": 900,
        "chunker": "markdown",
    }


async def test_a_version_is_copied_for_re_chunking_through_the_catalog() -> None:
    catalog = _tagging_catalog()
    bridge = CatalogVersionCopier(copy_manifest=catalog.copy_manifest)
    stored = await catalog.store_manifest(
        StoreManifestCommand(
            library="/acme/payments",
            ref="v1.4.0",
            kind=RefKind.TAG,
            commit_sha="a" * 40,
            articles=[
                ArticleIn(
                    path="a.md",
                    blob_sha="1" * 40,
                    content_version=PARSER_VERSION,
                    title="A",
                    tags=["x"],
                    front_matter={"tags": ["x"]},
                    content="# A",
                )
            ],
        )
    )
    await catalog.activate_manifest(ActivateManifestCommand(manifest_id=stored.manifest_id))

    copied = await bridge.copy("/acme/payments", "v1.4.0", content_version=PARSER_VERSION)

    assert copied is not None
    assert copied.manifest_id != stored.manifest_id
    assert (copied.kind, copied.commit_sha) == (IngestionRefKind.TAG, "a" * 40)
    assert copied.articles == (
        CopiedArticle(
            path="a.md",
            blob_sha="1" * 40,
            title="A",
            front_matter={"tags": ["x"]},
            tags=("x",),
            content="# A",
        ),
    )
    with pytest.raises(StoredTextOutdatedError):
        await bridge.copy("/acme/payments", "v1.4.0", content_version=PARSER_VERSION + 1)
    assert await bridge.copy("/acme/payments", "nope", content_version=PARSER_VERSION) is None
    assert await bridge.copy("/acme/nope", "v1.4.0", content_version=PARSER_VERSION) is None


async def test_the_chunking_settings_reach_the_importer() -> None:
    catalog = _tagging_catalog()
    await CatalogLibrarySettings(set_library_settings=catalog.set_library_settings).save(
        "/acme/payments",
        PathSelection.of(["docs/"]),
        (),
        ChunkingConfig(split_depth=3, min_chars=5),
    )

    source = await CatalogLibrarySources(
        get_library=catalog.get_library, list_renames=catalog.list_renames
    ).get("/acme/payments")

    assert source.chunking == ChunkingConfig(split_depth=3, min_chars=5)


async def test_stored_articles_are_found_through_the_catalog_by_parser_version() -> None:
    catalog = _tagging_catalog()
    bridge = CatalogStoredArticles(find_stored_articles=catalog.find_stored_articles)
    await catalog.store_manifest(
        StoreManifestCommand(
            library="/acme/payments",
            ref="v1.4.0",
            kind=RefKind.TAG,
            commit_sha="a" * 40,
            articles=[
                ArticleIn(
                    path="a.md",
                    blob_sha="1" * 40,
                    content_version=PARSER_VERSION,
                    title="A",
                    tags=["api", "x"],
                    front_matter={"tags": ["x"]},
                    content="# A\n",
                )
            ],
        )
    )
    files = [("a.md", "1" * 40), ("b.md", "2" * 40)]

    found = await bridge.find("/acme/payments", "v1.4.0", PARSER_VERSION, files)

    assert found == [
        StoredArticle(
            path="a.md", blob_sha="1" * 40, title="A", front_matter={"tags": ["x"]}, content="# A\n"
        )
    ]
    assert await bridge.find("/acme/payments", "v1.4.0", PARSER_VERSION + 1, files) == []
    assert await bridge.find("/acme/unknown", "v1.4.0", PARSER_VERSION, files) == []


async def test_the_searcher_gets_identitys_role_as_retrievals_account_role() -> None:
    async def memberships(query: MembershipsQuery) -> AccountMemberships | None:
        return AccountMemberships(role=Role.ADMIN, groups=[query.account_id])

    searcher = await IdentitySearchers(get_memberships=memberships, caller=lambda: "a1").current()

    assert searcher is not None
    assert searcher.role is AccountRole.ADMIN
    assert searcher.groups == frozenset({"a1"})


async def test_an_account_identity_does_not_know_searches_as_a_user() -> None:
    asked: list[str] = []

    async def memberships(query: MembershipsQuery) -> AccountMemberships | None:
        asked.append(query.account_id)
        return None

    searcher = await IdentitySearchers(get_memberships=memberships, caller=lambda: "a1").current()

    assert searcher is not None
    assert asked == ["a1"]
    assert searcher.role is AccountRole.USER
    assert searcher.groups == frozenset()


def test_every_identity_role_is_an_account_role() -> None:
    # The searchers bridge converts with AccountRole(role.value) inside a request.
    assert {AccountRole(role.value) for role in Role} == set(AccountRole)


@pytest.mark.parametrize("access", [CatalogAccess, IngestionAccess, RetrievalAccess])
def test_every_access_level_is_a_library_role(access: type[StrEnum]) -> None:
    # The access policy bridge converts with LibraryRole(access.value) inside a request.
    assert {LibraryRole(level.value) for level in access} == set(LibraryRole)
