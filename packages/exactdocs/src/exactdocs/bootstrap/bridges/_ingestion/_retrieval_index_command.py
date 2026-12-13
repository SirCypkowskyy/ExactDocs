"""Retrieval's index command for an imported version."""

from exactdocs.ingestion.models import ImportedVersion
from exactdocs.retrieval.dtos import ArticleChunksIn, ChunkHeadingIn, ChunkIn, IndexManifestCommand


def index_command(manifest_id: str, version: ImportedVersion) -> IndexManifestCommand:
    """Build retrieval's command (validates every chunk: off the event loop).

    Args:
        manifest_id: The pending manifest.
        version: The imported version, with its chunks.

    Returns:
        The command.
    """
    return IndexManifestCommand(
        manifest_id=manifest_id,
        library=version.library,
        ref=version.ref,
        config_hash=version.config_hash,
        articles=[
            ArticleChunksIn(
                path=a.path,
                blob_sha=a.blob_sha,
                tags=list(a.tags),
                chunks=[
                    ChunkIn(
                        heading_path=list(c.heading_path),
                        occurrence_index=c.occurrence_index,
                        part=c.part,
                        content=c.content,
                        content_hash=c.content_hash,
                        anchor=c.anchor,
                        code_languages=list(c.code_languages),
                        headings=None
                        if c.headings is None
                        else [
                            ChunkHeadingIn(
                                heading_path=list(h.heading_path),
                                anchor=h.anchor,
                                starts_chunk=h.starts_chunk,
                            )
                            for h in c.headings
                        ],
                    )
                    for c in a.chunks
                ],
            )
            for a in version.articles
        ],
    )
