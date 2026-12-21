"""What a library imports from.

Its chunking settings, the files it selects, its ``context7.json`` and the versions it has;
its repository, the credential git reads it with and the refs its remote advertises.
"""

from exactdocs.ingestion.models._sources._chunking import ChunkingConfig
from exactdocs.ingestion.models._sources._context7 import Context7Config, PreviousVersion
from exactdocs.ingestion.models._sources._git import (
    AccessToken,
    Credential,
    DeployKey,
    ProposedId,
    RemoteRef,
    RemoteRefs,
    RepositoryHost,
    RepositoryUrl,
    ResolvedRef,
    branch_name,
    check_credential_fits,
    dump_credential,
    load_credential,
    ref_tips,
    resolve_ref,
)
from exactdocs.ingestion.models._sources._selection import PathSelection
from exactdocs.ingestion.models._sources._versions import ImportedRef

__all__ = [
    "AccessToken",
    "ChunkingConfig",
    "Context7Config",
    "Credential",
    "DeployKey",
    "ImportedRef",
    "PathSelection",
    "PreviousVersion",
    "ProposedId",
    "RemoteRef",
    "RemoteRefs",
    "RepositoryHost",
    "RepositoryUrl",
    "ResolvedRef",
    "branch_name",
    "check_credential_fits",
    "dump_credential",
    "load_credential",
    "ref_tips",
    "resolve_ref",
]
