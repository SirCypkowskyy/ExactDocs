"""Wiring of the identity domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self

from exactdocs.identity.models import (
    AccessPolicy,
    LibraryCreationPolicy,
    LibraryRole,
    SignInPolicy,
    default_library_role_rule,
)
from exactdocs.identity.ports.driven import (
    AccessAssertionVerifier,
    AccessLog,
    AccountRepository,
    ExternalIdentityRepository,
    FailedSignInLog,
    LibraryGrantRepository,
    PasswordHasher,
    PreferencesRepository,
    PrivateLibraries,
    RoleRuleRepository,
    SecretBox,
    SessionRepository,
    SignInAttemptRepository,
    SignInProvider,
    TokenRepository,
)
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
from exactdocs.identity.use_cases import (
    AccountOperations,
    ExternalOperations,
    LibraryOperations,
    RoleRuleOperations,
    RoleRules,
    SignInOperations,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityModule:
    """The identity driving ports, ready to be exposed by driving adapters."""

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

    @classmethod
    def build(
        cls,
        *,
        repository: AccountRepository,
        sessions: SessionRepository,
        tokens: TokenRepository,
        hasher: PasswordHasher,
        failures: FailedSignInLog,
        externals: ExternalIdentityRepository,
        library_grants: LibraryGrantRepository,
        access_log: AccessLog,
        attempts: SignInAttemptRepository,
        box: SecretBox,
        clock: Clock,
        preferences: PreferencesRepository,
        providers: Mapping[str, SignInProvider] = MappingProxyType({}),
        policies: Mapping[str, SignInPolicy] = MappingProxyType({}),
        library_creation: LibraryCreationPolicy | None = None,
        access_verifier: AccessAssertionVerifier | None = None,
        access_policy: AccessPolicy | None = None,
        role_rules: RoleRuleRepository | None = None,
        private_libraries: PrivateLibraries | None = None,
        default_library_role: LibraryRole | None = None,
    ) -> Self:
        """Assemble the use cases around the given driven adapters.

        Args:
            library_creation: Optional instance-wide creation allowlist.
            repository: Where accounts are stored.
            sessions: Where browser sessions are stored.
            tokens: Where API tokens are stored.
            hasher: The password hasher.
            failures: The log of failed sign-ins, for the throttle.
            externals: The links of external identities to accounts (kept even when no
                provider is configured: their accounts must still lose access).
            library_grants: Who holds which role on which library.
            access_log: The log of grants, revocations, ownership transfers and deletions.
            attempts: Where started external sign-ins wait for their callback.
            box: Seals the refresh tokens of external identities.
            clock: The current time.
            preferences: Where each account's interface preferences are saved.
            providers: The configured identity providers, by name.
            policies: Their policies, by the same names.
            access_verifier: Checks Cloudflare Access tokens; ``None`` when Access is off.
            access_policy: Who Cloudflare Access signs in; given with ``access_verifier``.
            role_rules: The role rules admins added; ``None`` for the configured ones only.
            private_libraries: Which libraries are private, which a rule for every library
                leaves out; ``None`` makes such a rule reach no library.
            default_library_role: ``[auth].default_library_role``: the role every enabled
                account holds on every library that is not private; ``None`` for none.

        Returns:
            The module, its driving ports wired.

        Raises:
            ValueError: ``providers`` and ``policies`` do not name the same providers, or only
                one of ``access_verifier`` and ``access_policy`` is given.
        """
        if providers.keys() != policies.keys() or any(n != p.name for n, p in policies.items()):
            message = "every sign-in provider needs its policy, under the same name"
            raise ValueError(message)
        if (access_verifier is None) != (access_policy is None):
            message = "Cloudflare Access needs both its verifier and its policy"
            raise ValueError(message)
        rules = RoleRules(
            policies=policies,
            stored=role_rules,
            library_creation=library_creation,
            private=private_libraries,
            default_role=None
            if default_library_role is None
            else default_library_role_rule(default_library_role),
        )
        sign_in_ops = SignInOperations.build(
            repository=repository,
            sessions=sessions,
            tokens=tokens,
            hasher=hasher,
            failures=failures,
            externals=externals,
            clock=clock,
            policies=policies,
            access_verifier=access_verifier,
            access_policy=access_policy,
        )
        account_ops = AccountOperations.build(
            repository=repository,
            sessions=sessions,
            tokens=tokens,
            hasher=hasher,
            failures=failures,
            externals=externals,
            preferences=preferences,
            clock=clock,
            authenticate=sign_in_ops.authenticate,
            rules=rules,
        )
        external_ops = ExternalOperations.build(
            providers=providers,
            policies=policies,
            attempts=attempts,
            repository=repository,
            externals=externals,
            sessions=sessions,
            box=box,
            clock=clock,
            identify_caller=sign_in_ops.identify_caller,
            rules=rules,
        )
        role_rule_ops = RoleRuleOperations.build(
            repository=repository,
            externals=externals,
            library_grants=library_grants,
            access_log=access_log,
            clock=clock,
            rules=rules,
            library_creation=library_creation,
        )
        library_ops = LibraryOperations.build(
            repository=repository,
            externals=externals,
            library_grants=library_grants,
            access_log=access_log,
            clock=clock,
            rules=rules,
            private_libraries=private_libraries,
        )
        return cls(
            get_setup_state=sign_in_ops.get_setup_state,
            create_first_admin=sign_in_ops.create_first_admin,
            authenticate=sign_in_ops.authenticate,
            sign_in=sign_in_ops.sign_in,
            sign_out=sign_in_ops.sign_out,
            identify_caller=sign_in_ops.identify_caller,
            identify_access_caller=sign_in_ops.identify_access_caller,
            get_session_state=sign_in_ops.get_session_state,
            reset_password=account_ops.reset_password,
            change_password=account_ops.change_password,
            list_users=account_ops.list_users,
            create_user=account_ops.create_user,
            set_user_disabled=account_ops.set_user_disabled,
            create_token=account_ops.create_token,
            login_for_token=account_ops.login_for_token,
            list_tokens=account_ops.list_tokens,
            list_all_tokens=account_ops.list_all_tokens,
            revoke_token=account_ops.revoke_token,
            identify_token=sign_in_ops.identify_token,
            identify_external_token=external_ops.identify_external_token,
            start_external_sign_in=external_ops.start_external_sign_in,
            finish_external_sign_in=external_ops.finish_external_sign_in,
            get_provider_icon=external_ops.get_provider_icon,
            list_account_providers=external_ops.list_account_providers,
            start_account_link=external_ops.start_account_link,
            unlink_provider=external_ops.unlink_provider,
            revalidate_external_accounts=external_ops.revalidate_external_accounts,
            can_create_library=role_rule_ops.can_create_library,
            get_memberships=role_rule_ops.get_memberships,
            resolve_library_roles=role_rule_ops.resolve_library_roles,
            claim_library=library_ops.claim_library,
            drop_library_grants=library_ops.drop_library_grants,
            mark_library_private=library_ops.mark_library_private,
            list_role_rules=role_rule_ops.list_role_rules,
            add_role_rule=role_rule_ops.add_role_rule,
            remove_role_rule=role_rule_ops.remove_role_rule,
            grant_library_role=library_ops.grant_library_role,
            revoke_library_role=library_ops.revoke_library_role,
            list_library_grants=library_ops.list_library_grants,
            list_library_access_log=library_ops.list_library_access_log,
            list_access_log=library_ops.list_access_log,
            transfer_library=library_ops.transfer_library,
            get_preferences=account_ops.get_preferences,
            save_preferences=account_ops.save_preferences,
            find_leaderboard_people=account_ops.find_leaderboard_people,
        )
