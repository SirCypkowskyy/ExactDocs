"""Where a library's repository is and how git reads it.

Its checked URL and host, the credential a private one is read with, and the refs its remote
advertises, pinned to commits.
"""

from exactdocs.ingestion.models._sources._git._credentials import (
    AccessToken,
    Credential,
    DeployKey,
    GitHubAppAccess,
    GitSecret,
    check_credential_fits,
    dump_credential,
    load_credential,
)
from exactdocs.ingestion.models._sources._git._issued import IssuedAccess
from exactdocs.ingestion.models._sources._git._refs import (
    RemoteRef,
    RemoteRefs,
    ResolvedRef,
    branch_name,
    ref_tips,
    resolve_ref,
)
from exactdocs.ingestion.models._sources._git._urls import ProposedId, RepositoryHost, RepositoryUrl

__all__ = [
    "AccessToken",
    "Credential",
    "DeployKey",
    "GitHubAppAccess",
    "GitSecret",
    "IssuedAccess",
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
