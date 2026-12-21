"""The catalog's tables, described with SQLAlchemy Core for SQLite and PostgreSQL alike."""

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
)

# The catalog's tables, prefixed `catalog_`. The schema itself is created by an Alembic revision
# in `exactdocs.bootstrap`; this is only the adapter's query-side description of it.
metadata = MetaData()


libraries = Table(
    "catalog_libraries",
    metadata,
    Column("id", Text, primary_key=True),
    Column("title", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("host", Text, nullable=False),
    Column("default_branch", Text),
    Column("pinned_version", Text),  # LIB-10: written only by `pin_default`, never by `save`
    Column("settings", Text, nullable=False),
    Column("title_edited", Boolean, nullable=False, server_default="0"),
    Column("description_edited", Boolean, nullable=False, server_default="0"),
    # LIB-06: a JSON list, written only by `follow_readme`, never by `save`
    Column("rules", Text, nullable=False, server_default="[]"),
)


library_versions = Table(
    "catalog_library_versions",
    metadata,
    Column(
        "library_id", Text, ForeignKey("catalog_libraries.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("ref", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("commit_sha", Text, nullable=False),
    Column("imported_at", Text, nullable=False),
    Column("origin", Text, nullable=False, server_default="manual"),  # set once, at creation
)


manifests = Table(
    "catalog_manifests",
    metadata,
    Column("id", Text, primary_key=True),
    Column(
        "library_id", Text, ForeignKey("catalog_libraries.id", ondelete="CASCADE"), nullable=False
    ),
    Column("ref", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("commit_sha", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("superseded_at", Text),
    Column("origin", Text, nullable=False, server_default="manual"),  # for a new version
    Column("renamed_from", Text),  # the version its rename map was detected against (#201)
)


article_contents = Table(
    "catalog_article_contents",
    metadata,
    Column("blob_sha", Text, primary_key=True),
    Column("content_version", Integer, primary_key=True),
    Column("content", Text, nullable=False),
)


manifest_entries = Table(
    "catalog_manifest_entries",
    metadata,
    Column(
        "manifest_id",
        Text,
        ForeignKey("catalog_manifests.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("path", Text, primary_key=True),
    Column("blob_sha", Text, nullable=False),
    Column("content_version", Integer, nullable=False),
    Column("title", Text, nullable=False),
    Column("tags", Text, nullable=False),  # JSON list: every tag (`ManifestEntry.all_tags`)
    Column("front_matter", Text, nullable=False),  # JSON object
    Column("size", Integer, nullable=False),
    # JSON list of {"tag", "path"}: path is where the tag was set (this one or an older name)
    Column("manual_tags", Text, nullable=False, server_default="[]"),
    Column("imported_tags", Text),  # JSON list; NULL without manual tags (then it is `tags`)
    # JSON lists: the imported tags by source; both NULL when not recorded (stored before #215)
    Column("front_matter_tags", Text),
    Column("rule_tags", Text),
    ForeignKeyConstraint(
        ["blob_sha", "content_version"],
        ["catalog_article_contents.blob_sha", "catalog_article_contents.content_version"],
    ),
    # Created by migration 5f87041a0ed2; named here so the metadata says what the queries use:
    # garbage collection, and ``SqliteStoredArticles`` finding a file by its content.
    Index("ix_catalog_manifest_entries_content", "blob_sha", "content_version"),
)


manifest_renames = Table(
    "catalog_manifest_renames",
    metadata,
    Column(
        "manifest_id",
        Text,
        ForeignKey("catalog_manifests.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("old_path", Text, primary_key=True),
    Column("from_ref", Text, nullable=False),
    Column("new_path", Text, nullable=False),
    Column("similarity", Integer, nullable=False),
)


manifest_instructions = Table(
    "catalog_manifest_instructions",
    metadata,
    Column(
        "manifest_id",
        Text,
        ForeignKey("catalog_manifests.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("path", Text, primary_key=True),
    Column("content", Text, nullable=False),
)


manual_tags = Table(
    "catalog_manual_tags",
    metadata,
    Column(
        "library_id", Text, ForeignKey("catalog_libraries.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("path", Text, primary_key=True),
    Column("tags", Text, nullable=False),  # JSON list, never empty
)


image_blobs = Table(
    "catalog_image_blobs",
    metadata,
    Column("blob_sha", Text, primary_key=True),
    Column("content_type", Text, nullable=False),
    Column("data", LargeBinary, nullable=False),
)


manifest_images = Table(
    "catalog_manifest_images",
    metadata,
    Column(
        "manifest_id",
        Text,
        ForeignKey("catalog_manifests.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("path", Text, primary_key=True),
    Column("blob_sha", Text, ForeignKey("catalog_image_blobs.blob_sha"), nullable=False),
)


library_logos = Table(
    "catalog_library_logos",
    metadata,
    Column(
        "library_id", Text, ForeignKey("catalog_libraries.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("digest", Text, nullable=False),  # `LibraryLogo.digest`, read into `Library.logo`
    Column("content_type", Text, nullable=False),
    Column("data", LargeBinary, nullable=False),
    Column("path", Text, nullable=False),
    Column("ref", Text, nullable=False),
)
