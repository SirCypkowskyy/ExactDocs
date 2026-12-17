"""Identity use cases. Each one satisfies a driving port structurally, without inheriting it."""

from exactdocs.identity.use_cases._accounts._passwords import (
    ChangePasswordUseCase,
    ResetPasswordUseCase,
)
from exactdocs.identity.use_cases._accounts._preferences import (
    FindLeaderboardPeopleUseCase,
    GetPreferencesUseCase,
    SavePreferencesUseCase,
)
from exactdocs.identity.use_cases._accounts._tokens import (
    CreateTokenUseCase,
    ListAllTokensUseCase,
    ListTokensUseCase,
    LoginForTokenUseCase,
    RevokeTokenUseCase,
)
from exactdocs.identity.use_cases._accounts._users import (
    CreateUserUseCase,
    ListUsersUseCase,
    SetUserDisabledUseCase,
)
from exactdocs.identity.use_cases._external._attempts import (
    StartAccountLinkUseCase,
    StartExternalSignInUseCase,
)
from exactdocs.identity.use_cases._external._callback import FinishExternalSignInUseCase
from exactdocs.identity.use_cases._external._links import (
    GetProviderIconUseCase,
    ListAccountProvidersUseCase,
    UnlinkProviderUseCase,
)
from exactdocs.identity.use_cases._external._revalidation import RevalidateExternalAccountsUseCase
from exactdocs.identity.use_cases._external._tokens import IdentifyExternalTokenUseCase
from exactdocs.identity.use_cases._libraries._access_log import (
    ListAccessLogUseCase,
    ListLibraryAccessLogUseCase,
)
from exactdocs.identity.use_cases._libraries._grants import (
    GrantLibraryRoleUseCase,
    ListLibraryGrantsUseCase,
    RevokeLibraryRoleUseCase,
    TransferLibraryUseCase,
)
from exactdocs.identity.use_cases._libraries._lifecycle import (
    ClaimLibraryUseCase,
    DropLibraryGrantsUseCase,
    MarkLibraryPrivateUseCase,
)
from exactdocs.identity.use_cases._libraries._sharing import Sharing
from exactdocs.identity.use_cases._role_rules._admin import (
    AddRoleRuleUseCase,
    ListRoleRulesUseCase,
    RemoveRoleRuleUseCase,
    RuleAdmin,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._permissions import (
    CanCreateLibraryUseCase,
    GetMembershipsUseCase,
    ResolveLibraryRolesUseCase,
)
from exactdocs.identity.use_cases._sign_in._access import IdentifyAccessCallerUseCase
from exactdocs.identity.use_cases._sign_in._callers import (
    GetSessionStateUseCase,
    IdentifyCallerUseCase,
    IdentifyTokenUseCase,
)
from exactdocs.identity.use_cases._sign_in._local import (
    AuthenticateUseCase,
    CreateFirstAdminUseCase,
    GetSetupStateUseCase,
    SignInUseCase,
    SignOutUseCase,
)

__all__ = [
    "AddRoleRuleUseCase",
    "AuthenticateUseCase",
    "CanCreateLibraryUseCase",
    "ChangePasswordUseCase",
    "ClaimLibraryUseCase",
    "CreateFirstAdminUseCase",
    "CreateTokenUseCase",
    "CreateUserUseCase",
    "DropLibraryGrantsUseCase",
    "FindLeaderboardPeopleUseCase",
    "FinishExternalSignInUseCase",
    "GetMembershipsUseCase",
    "GetPreferencesUseCase",
    "GetProviderIconUseCase",
    "GetSessionStateUseCase",
    "GetSetupStateUseCase",
    "GrantLibraryRoleUseCase",
    "IdentifyAccessCallerUseCase",
    "IdentifyCallerUseCase",
    "IdentifyExternalTokenUseCase",
    "IdentifyTokenUseCase",
    "ListAccessLogUseCase",
    "ListAccountProvidersUseCase",
    "ListAllTokensUseCase",
    "ListLibraryAccessLogUseCase",
    "ListLibraryGrantsUseCase",
    "ListRoleRulesUseCase",
    "ListTokensUseCase",
    "ListUsersUseCase",
    "LoginForTokenUseCase",
    "MarkLibraryPrivateUseCase",
    "RemoveRoleRuleUseCase",
    "ResetPasswordUseCase",
    "ResolveLibraryRolesUseCase",
    "RevalidateExternalAccountsUseCase",
    "RevokeLibraryRoleUseCase",
    "RevokeTokenUseCase",
    "RoleRules",
    "RuleAdmin",
    "SavePreferencesUseCase",
    "SetUserDisabledUseCase",
    "Sharing",
    "SignInUseCase",
    "SignOutUseCase",
    "StartAccountLinkUseCase",
    "StartExternalSignInUseCase",
    "TransferLibraryUseCase",
    "UnlinkProviderUseCase",
]
