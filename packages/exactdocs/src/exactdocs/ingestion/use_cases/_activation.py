"""Make an imported version the one served, under the library's tag lock."""

from exactdocs.ingestion.ports.driven import ChunkIndex, LibraryLocks, VersionPublisher


async def activate(
    versions: VersionPublisher,
    index: ChunkIndex,
    tag_locks: LibraryLocks,
    library: str,
    manifest_id: str,
) -> None:
    """Give the manifest its library's manual tags, chunks included, then activate it.

    Last, so a tag set while the version was stored and indexed counts too.

    Args:
        versions: Publishes the version.
        index: Where the chunks' tags are refreshed.
        tag_locks: The library's tag lock.
        library: The library ID.
        manifest_id: The pending manifest.
    """
    async with tag_locks.of(library):
        tagged = await versions.apply_manual_tags(manifest_id)
        if tagged:
            await index.retag(manifest_id, tagged)
        await versions.activate(manifest_id)
