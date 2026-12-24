"""``IdentityPorts``: the identity's driving ports, the fields of ``IdentityModule``."""

from dataclasses import dataclass

from exactdocs.identity.ports.driving import (
    AddRoleRule,
    Authenticate,
    CanCreateLibrary,
    ChangePassword,
    ClaimLibrary,
    CreateFirstAdmin,
    CreateToken,
    CreateUser,
    DropLibraryGrants,
    FindLeaderboardPeople,
    FinishExternalSignIn,
    GetMemberships,
    GetPreferences,
    GetProviderIcon,
    GetSessionState,
    GetSetupState,
    GrantLibraryRole,
    IdentifyAccessCaller,
    IdentifyCaller,
    IdentifyExternalToken,
    IdentifyToken,
    ListAccessLog,
    ListAccountProviders,
    ListAllTokens,
    ListLibraryAccessLog,
    ListLibraryGrants,
    ListRoleRules,
    ListTokens,
    ListUsers,
    LoginForToken,
    MarkLibraryPrivate,
    RemoveRoleRule,
    ResetPassword,
    ResolveLibraryRoles,
    RevalidateExternalAccounts,
    RevokeLibraryRole,
    RevokeToken,
    SavePreferences,
    SetUserDisabled,
    SignIn,
    SignOut,
    StartAccountLink,
    StartExternalSignIn,
    TransferLibrary,
    UnlinkProvider,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityPorts:
    """The identity driving ports, one field per use case."""

    get_setup_state: GetSetupState
    """Tell whether the first admin is still to be created."""
    create_first_admin: CreateFirstAdmin
    """Create the first admin account (once)."""
    authenticate: Authenticate
    """Check a username and password, under the sign-in throttle."""
    sign_in: SignIn
    """Exchange credentials for a browser session."""
    sign_out: SignOut
    """End a browser session."""
    identify_caller: IdentifyCaller
    """Resolve a session token to its account."""
    identify_access_caller: IdentifyAccessCaller
    """Resolve a Cloudflare Access token to its account (refuses every token when not set up)."""
    get_session_state: GetSessionState
    """Tell the UI whether setup is due and who is signed in."""
    reset_password: ResetPassword
    """Set a new password for an account (operators only)."""
    change_password: ChangePassword
    """A signed-in person changes their own password (the current one checked, throttled)."""
    list_users: ListUsers
    """List every local account (operators only)."""
    create_user: CreateUser
    """Create a further local account (operators only; there is no self-signup)."""
    set_user_disabled: SetUserDisabled
    """Disable or enable an account (operators only)."""
    create_token: CreateToken
    """Create an API token for the caller."""
    login_for_token: LoginForToken
    """Exchange credentials for an API token (the CLI's login)."""
    list_tokens: ListTokens
    """List the caller's API tokens."""
    list_all_tokens: ListAllTokens
    """List every account's API tokens with their owners (operators)."""
    revoke_token: RevokeToken
    """Revoke one of the caller's API tokens."""
    identify_token: IdentifyToken
    """Resolve an API token to its account."""
    identify_external_token: IdentifyExternalToken
    """Resolve an ID token of a sign-in provider (MCP's OAuth) to who it acts as."""
    start_external_sign_in: StartExternalSignIn
    """Start a sign-in through a configured identity provider."""
    finish_external_sign_in: FinishExternalSignIn
    """Finish an external sign-in (the provider's callback) and start a session, or a link."""
    get_provider_icon: GetProviderIcon
    """Return a provider's own icon, for ExactDocs to serve."""
    list_account_providers: ListAccountProviders
    """List the signed-in account's providers, linked or not."""
    start_account_link: StartAccountLink
    """Start linking an identity of a provider to the signed-in account."""
    unlink_provider: UnlinkProvider
    """Unlink the signed-in account's identity of a provider (never its last way in)."""
    revalidate_external_accounts: RevalidateExternalAccounts
    """Check again the memberships of the external identities that are due."""
    can_create_library: CanCreateLibrary
    """Resolve the instance-wide creation permission."""
    get_memberships: GetMemberships
    """An account's role and groups, for rules another domain keeps about them (#731)."""
    resolve_library_roles: ResolveLibraryRoles
    """Tell what an account may do with libraries (the highest role it or its groups hold)."""
    claim_library: ClaimLibrary
    """Make an account the creator of a new library."""
    drop_library_grants: DropLibraryGrants
    """Drop every grant on a removed library."""
    mark_library_private: MarkLibraryPrivate
    """Note whether a library is private, which a role rule for every library leaves out."""
    list_role_rules: ListRoleRules
    """List every role rule and the providers rules can name (operators)."""
    add_role_rule: AddRoleRule
    """Add a role rule (operators)."""
    remove_role_rule: RemoveRoleRule
    """Remove a stored role rule (operators)."""
    grant_library_role: GrantLibraryRole
    """Give a user or a group a role on a library (library admins; creators for admins)."""
    revoke_library_role: RevokeLibraryRole
    """Take a role away from a user or a group."""
    list_library_grants: ListLibraryGrants
    """List who holds a role on a library (library admins)."""
    list_library_access_log: ListLibraryAccessLog
    """Read a library's access log (library admins)."""
    list_access_log: ListAccessLog
    """Read the access log of every library, removed ones included (operators)."""
    transfer_library: TransferLibrary
    """Hand a library over to another user (its creator only)."""
    get_preferences: GetPreferences
    """Return an account's interface preferences, or the defaults when it saved none."""
    save_preferences: SavePreferences
    """Save an account's interface preferences."""
    find_leaderboard_people: FindLeaderboardPeople
    """Tell which accounts may be shown by name on the people leaderboard (they opted in)."""
