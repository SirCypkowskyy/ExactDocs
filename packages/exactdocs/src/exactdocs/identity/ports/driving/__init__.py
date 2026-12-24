"""Driving (primary) ports: what the outside world may ask identity to do.

Each module holds the ports of one topic; import them from this package.

- ``_accounts``: users, passwords, API tokens and interface preferences.
- ``_external``: sign-in through an identity provider, and an account's links to its providers.
- ``_libraries``: what an account may do with libraries, their grants, ownership and access log.
- ``_role_rules``: role rules, and the role and groups of an account.
- ``_sign_in``: setup, sign-in with a password, and whom a session or a token stands for.
"""

from exactdocs.identity.ports.driving._accounts import (
    ChangePassword,
    CreateToken,
    CreateUser,
    FindLeaderboardPeople,
    GetPreferences,
    ListAllTokens,
    ListTokens,
    ListUsers,
    ResetPassword,
    RevokeToken,
    SavePreferences,
    SetUserDisabled,
)
from exactdocs.identity.ports.driving._external import (
    FinishExternalSignIn,
    GetProviderIcon,
    IdentifyExternalToken,
    ListAccountProviders,
    RevalidateExternalAccounts,
    StartAccountLink,
    StartExternalSignIn,
    UnlinkProvider,
)
from exactdocs.identity.ports.driving._libraries import (
    CanCreateLibrary,
    ClaimLibrary,
    DropLibraryGrants,
    GrantLibraryRole,
    ListAccessLog,
    ListLibraryAccessLog,
    ListLibraryGrants,
    MarkLibraryPrivate,
    ResolveLibraryRoles,
    RevokeLibraryRole,
    TransferLibrary,
)
from exactdocs.identity.ports.driving._role_rules import (
    AddRoleRule,
    GetMemberships,
    ListRoleRules,
    RemoveRoleRule,
)
from exactdocs.identity.ports.driving._sign_in import (
    Authenticate,
    CreateFirstAdmin,
    GetSessionState,
    GetSetupState,
    IdentifyAccessCaller,
    IdentifyCaller,
    IdentifyToken,
    LoginForToken,
    SignIn,
    SignOut,
)

__all__ = [
    "AddRoleRule",
    "Authenticate",
    "CanCreateLibrary",
    "ChangePassword",
    "ClaimLibrary",
    "CreateFirstAdmin",
    "CreateToken",
    "CreateUser",
    "DropLibraryGrants",
    "FindLeaderboardPeople",
    "FinishExternalSignIn",
    "GetMemberships",
    "GetPreferences",
    "GetProviderIcon",
    "GetSessionState",
    "GetSetupState",
    "GrantLibraryRole",
    "IdentifyAccessCaller",
    "IdentifyCaller",
    "IdentifyExternalToken",
    "IdentifyToken",
    "ListAccessLog",
    "ListAccountProviders",
    "ListAllTokens",
    "ListLibraryAccessLog",
    "ListLibraryGrants",
    "ListRoleRules",
    "ListTokens",
    "ListUsers",
    "LoginForToken",
    "MarkLibraryPrivate",
    "RemoveRoleRule",
    "ResetPassword",
    "ResolveLibraryRoles",
    "RevalidateExternalAccounts",
    "RevokeLibraryRole",
    "RevokeToken",
    "SavePreferences",
    "SetUserDisabled",
    "SignIn",
    "SignOut",
    "StartAccountLink",
    "StartExternalSignIn",
    "TransferLibrary",
    "UnlinkProvider",
]
