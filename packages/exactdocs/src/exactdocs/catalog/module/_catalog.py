"""``CatalogModule``: the catalog's driving ports, and the build that wires them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.module._articles import ArticlePorts
from exactdocs.catalog.module._libraries import LibraryPorts
from exactdocs.catalog.module._manifests import ManifestPorts
from exactdocs.catalog.module._profile import ProfilePorts
from exactdocs.catalog.module._renames import RenamePorts
from exactdocs.catalog.module._stand_ins import (
    EveryoneMayDoAnything,
    NoTitles,
    ScannedArticleCounts,
)
from exactdocs.catalog.module._tags import TagPorts
from exactdocs.catalog.module._versions import VersionPorts
from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleCounts,
    ArticleTitleFinder,
    EntrySearch,
    ImportedTagWriter,
    InstructionFileReader,
    LibraryLogos,
    LibraryRepository,
    ManifestCopier,
    ManifestRepository,
    StoredArticleFinder,
)
from exactdocs.catalog.ports.driving import (
    ActivateManifest,
    ApplyLogo,
    ApplyManualTags,
    ApplyReadme,
    CollectGarbage,
    CopyManifest,
    CreateLibrary,
    DiscardLibrary,
    DiscardPendingManifests,
    FindStoredArticles,
    GetActiveManifest,
    GetArticle,
    GetArticleTitles,
    GetAsset,
    GetInstructionFiles,
    GetLibrary,
    GetLogo,
    GetManifestStates,
    GetVersionTags,
    IsLibraryIdTaken,
    ListArticles,
    ListDefaultManifests,
    ListLibraries,
    ListRenames,
    ListTags,
    ListVersions,
    PinDefaultVersion,
    RemoveLibrary,
    RemoveVersion,
    ReplaceRenames,
    ResolveRenamedPath,
    ResolveVersion,
    SetImportedTags,
    SetLibrarySettings,
    SetManualTags,
    StoreManifest,
    UpdateLibrary,
)
from exactdocs.catalog.use_cases import ManualTagger
from exactdocs_kernel import Clock, SystemClock


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogModule:
    """The catalog's driving ports, ready to be exposed by driving adapters."""

    list_libraries: ListLibraries
    """List a page of libraries and their indexed versions."""
    create_library: CreateLibrary
    """Add a library without versions."""
    discard_library: DiscardLibrary
    """Remove a library that has no versions yet (the undo of ``CreateLibrary``)."""
    is_library_id_taken: IsLibraryIdTaken
    """Probe a proposed ID for an authorized creator without granting read access."""
    get_library: GetLibrary
    """Fetch one library; raises ``LibraryNotFoundError`` when it is missing."""
    resolve_version: ResolveVersion
    """Resolve a context7-style ID to the one version it names."""
    resolve_renamed_path: ResolveRenamedPath
    """Follow a path across the renames git detected when the version was imported."""
    list_renames: ListRenames
    """List every rename stored with a version (same errors as ``ResolveRenamedPath``)."""
    store_manifest: StoreManifest
    """Store a version's articles as a pending manifest; nothing changes for readers yet."""
    activate_manifest: ActivateManifest
    """Make a pending manifest what its version serves, all at once."""
    list_versions: ListVersions
    """Lists a library's versions, filtered and sorted."""
    list_articles: ListArticles
    """List the articles of a version (default version without a ref), sorted by path."""
    list_tags: ListTags
    """Count the tags of a version's articles (default version without a ref), most used first."""
    get_article: GetArticle
    """Read one article of a version (default version without a ref)."""
    get_asset: GetAsset
    """Read one image of a version (default version without a ref)."""
    discard_pending_manifests: DiscardPendingManifests
    """Delete the pending manifests that match the command's filters (never "all")."""
    collect_garbage: CollectGarbage
    """Delete manifests superseded longer ago than the grace period, and unused contents."""
    get_manifest_states: GetManifestStates
    """Tell whether manifests are pending, active or superseded, for domains that hold their IDs."""
    get_article_titles: GetArticleTitles
    """Titles of a manifest's articles by path, for other domains (embedding input)."""
    get_active_manifest: GetActiveManifest
    """Name the manifest that serves a version, for domains that hold manifest IDs."""
    get_instruction_files: GetInstructionFiles
    """The instruction files kept with a manifest, for other domains (agentic retrieval)."""
    list_default_manifests: ListDefaultManifests
    """Name the active manifest of every library's default version, in one call."""
    update_library: UpdateLibrary
    """Set a library's title and/or description by hand; later README imports keep them."""
    pin_default_version: PinDefaultVersion
    """Pin the library's default version to an imported one, or unpin it (LIB-10)."""
    apply_readme: ApplyReadme
    """Take title and description from the README of a just-imported version."""
    apply_logo: ApplyLogo
    """Keep the logo of a just-imported default version, or remove the library's (#504)."""
    get_logo: GetLogo
    """Read a library's logo (#504)."""
    remove_version: RemoveVersion
    """Remove a version: it and its manifests are gone at once, in one transaction."""
    remove_library: RemoveLibrary
    """Remove a library with all its versions and manifests, in one transaction."""
    set_manual_tags: SetManualTags
    """Set the tags a user gives an article path by hand, for every version of the library."""
    apply_manual_tags: ApplyManualTags
    """Give a manifest the manual tags its library has now (before it is activated)."""
    set_library_settings: SetLibrarySettings
    """Replace a library's paths and tag rules, and its chunking unless it is left out."""
    get_version_tags: GetVersionTags
    """Name a version's active manifest with each article's path, front matter and imported tags."""
    set_imported_tags: SetImportedTags
    """Replace the imported tags of articles of a manifest in one transaction (manual ones stay)."""
    find_stored_articles: FindStoredArticles
    """Return what the library's manifests hold for these files: same path, blob and version."""
    replace_renames: ReplaceRenames
    """Replace the rename map of a version's active manifest and re-tag from the new map."""
    copy_manifest: CopyManifest
    """Copy a version's active manifest into a new pending one, with its articles' stored text."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        imported_tags: ImportedTagWriter,
        stored_articles: StoredArticleFinder,
        copier: ManifestCopier,
        clock: Clock | None = None,
        article_titles: ArticleTitleFinder | None = None,
        instruction_files: InstructionFileReader | None = None,
        access: AccessPolicy | None = None,
        entry_search: EntrySearch | None = None,
        logos: LibraryLogos | None = None,
        article_counts: ArticleCounts | None = None,
    ) -> Self:
        """Assemble the use cases around the given driven adapters.

        ``imported_tags`` rewrites the imported tags of the manifests ``manifests`` stores,
        ``copier`` copies them and ``stored_articles`` finds their articles by what they were
        imported from. ``article_titles`` looks titles up by path for other domains and
        confirms a path followed across versions; without it none are known (and no such path
        is confirmed). ``instruction_files`` reads the instruction files ``manifests``
        stores; without it none are read.

        Args:
            repository: Stores the libraries, their versions, settings and manual tags.
            manifests: Stores the manifests with their articles, images and renames.
            imported_tags: Rewrites the imported tags of stored manifests.
            stored_articles: Finds stored articles by path and blob SHA.
            copier: Copies a version's active manifest.
            clock: Tells the time; the system clock by default.
            article_titles: Looks article titles up by path; none are known without it.
            instruction_files: Reads the instruction files kept with a manifest; none without it.
            access: Library roles: what the caller may do with a library; everything without it.
            entry_search: Filters, sorts and pages entries in the store; without it every entry is
                read through ``manifests`` and sorted in memory (for tests).
            logos: Keeps each library's logo (shares its data with ``repository``, which reads
                ``Library.logo`` from it); without it no library has one.
            article_counts: Counts many versions' articles at once; without it each version's
                entries are read through ``manifests`` (for tests).

        Returns:
            The module, every driving port wired.
        """
        clock = clock or SystemClock()
        access = access or EveryoneMayDoAnything()
        titles = article_titles or NoTitles()
        tagger = ManualTagger(repository=repository, manifests=manifests)
        counts = article_counts or ScannedArticleCounts(manifests=manifests)
        libraries = LibraryPorts.build(
            repository=repository, manifests=manifests, access=access, counts=counts
        )
        versions = VersionPorts.build(
            repository=repository, manifests=manifests, access=access, counts=counts
        )
        renames = RenamePorts.build(
            repository=repository, manifests=manifests, titles=titles, access=access, tagger=tagger
        )
        stored = ManifestPorts.build(
            repository=repository, manifests=manifests, copier=copier, clock=clock
        )
        articles = ArticlePorts.build(
            repository=repository,
            manifests=manifests,
            access=access,
            titles=titles,
            stored_articles=stored_articles,
            entry_search=entry_search,
            instruction_files=instruction_files,
        )
        tags = TagPorts.build(
            repository=repository,
            manifests=manifests,
            access=access,
            imported_tags=imported_tags,
            tagger=tagger,
        )
        profile = ProfilePorts.build(repository=repository, access=access, logos=logos)
        return cls(
            list_libraries=libraries.list_libraries,
            create_library=libraries.create_library,
            discard_library=libraries.discard_library,
            is_library_id_taken=libraries.is_library_id_taken,
            get_library=libraries.get_library,
            resolve_version=versions.resolve_version,
            resolve_renamed_path=renames.resolve_renamed_path,
            list_renames=renames.list_renames,
            store_manifest=stored.store_manifest,
            activate_manifest=stored.activate_manifest,
            list_versions=versions.list_versions,
            list_articles=articles.list_articles,
            list_tags=tags.list_tags,
            get_article=articles.get_article,
            get_asset=articles.get_asset,
            discard_pending_manifests=stored.discard_pending_manifests,
            collect_garbage=stored.collect_garbage,
            get_manifest_states=stored.get_manifest_states,
            get_article_titles=articles.get_article_titles,
            get_active_manifest=stored.get_active_manifest,
            get_instruction_files=articles.get_instruction_files,
            list_default_manifests=stored.list_default_manifests,
            update_library=libraries.update_library,
            pin_default_version=versions.pin_default_version,
            apply_readme=profile.apply_readme,
            apply_logo=profile.apply_logo,
            get_logo=profile.get_logo,
            remove_version=versions.remove_version,
            remove_library=libraries.remove_library,
            set_manual_tags=tags.set_manual_tags,
            apply_manual_tags=tags.apply_manual_tags,
            set_library_settings=libraries.set_library_settings,
            get_version_tags=tags.get_version_tags,
            set_imported_tags=tags.set_imported_tags,
            find_stored_articles=articles.find_stored_articles,
            replace_renames=renames.replace_renames,
            copy_manifest=stored.copy_manifest,
        )
