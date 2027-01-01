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
    kind_of,
    load_credential,
)
from exactdocs.ingestion.models._sources._git._github_app import (
    GitHubAppMatch,
    GitHubAppProfile,
    GitHubAppRegistration,
    GitHubAppSetup,
    StoredGitHubApps,
    github_address,
    is_on_github,
)
from exactdocs.ingestion.models._sources._git._github_app_reach import (
    AppInstallation,
    AppLibrary,
    AppRepository,
    GitHubAppReach,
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
    "AppInstallation",
    "AppLibrary",
    "AppRepository",
    "Credential",
    "DeployKey",
    "GitHubAppAccess",
    "GitHubAppMatch",
    "GitHubAppProfile",
    "GitHubAppReach",
    "GitHubAppRegistration",
    "GitHubAppSetup",
    "GitSecret",
    "IssuedAccess",
    "ProposedId",
    "RemoteRef",
    "RemoteRefs",
    "RepositoryHost",
    "RepositoryUrl",
    "ResolvedRef",
    "StoredGitHubApps",
    "branch_name",
    "check_credential_fits",
    "dump_credential",
    "github_address",
    "is_on_github",
    "kind_of",
    "load_credential",
    "ref_tips",
    "resolve_ref",
]
