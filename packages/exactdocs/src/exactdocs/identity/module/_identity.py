"""``IdentityModule``: its driving ports and ``build``, which wires them."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self

from exactdocs.identity.models import (
    AccessPolicy,
    LibraryCreationPolicy,
    LibraryRole,
    SignInPolicy,
)
from exactdocs.identity.module._ports import IdentityPorts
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
from exactdocs.identity.use_cases import (
    AccountUseCases,
    ExternalSignInUseCases,
    LibraryUseCases,
    RoleRules,
    RoleRuleUseCases,
    SignInUseCases,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityModule(IdentityPorts):
    """The identity driving ports, ready to be exposed by driving adapters."""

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
            default_library_role=default_library_role,
        )
        sign_in_group = SignInUseCases.build(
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
        account_group = AccountUseCases.build(
            repository=repository,
            sessions=sessions,
            tokens=tokens,
            hasher=hasher,
            failures=failures,
            externals=externals,
            preferences=preferences,
            clock=clock,
            authenticate=sign_in_group.authenticate,
            rules=rules,
        )
        external_group = ExternalSignInUseCases.build(
            providers=providers,
            policies=policies,
            attempts=attempts,
            repository=repository,
            externals=externals,
            sessions=sessions,
            box=box,
            clock=clock,
            identify_caller=sign_in_group.identify_caller,
            rules=rules,
        )
        role_rule_group = RoleRuleUseCases.build(
            repository=repository,
            externals=externals,
            library_grants=library_grants,
            access_log=access_log,
            clock=clock,
            rules=rules,
            library_creation=library_creation,
        )
        library_group = LibraryUseCases.build(
            repository=repository,
            externals=externals,
            library_grants=library_grants,
            access_log=access_log,
            clock=clock,
            rules=rules,
            private_libraries=private_libraries,
        )
        return cls(
            get_setup_state=sign_in_group.get_setup_state,
            create_first_admin=sign_in_group.create_first_admin,
            authenticate=sign_in_group.authenticate,
            sign_in=sign_in_group.sign_in,
            sign_out=sign_in_group.sign_out,
            identify_caller=sign_in_group.identify_caller,
            identify_access_caller=sign_in_group.identify_access_caller,
            get_session_state=sign_in_group.get_session_state,
            reset_password=account_group.reset_password,
            change_password=account_group.change_password,
            list_users=account_group.list_users,
            create_user=account_group.create_user,
            set_user_disabled=account_group.set_user_disabled,
            create_token=account_group.create_token,
            login_for_token=account_group.login_for_token,
            list_tokens=account_group.list_tokens,
            list_all_tokens=account_group.list_all_tokens,
            revoke_token=account_group.revoke_token,
            identify_token=sign_in_group.identify_token,
            identify_external_token=external_group.identify_external_token,
            start_external_sign_in=external_group.start_external_sign_in,
            finish_external_sign_in=external_group.finish_external_sign_in,
            get_provider_icon=external_group.get_provider_icon,
            list_account_providers=external_group.list_account_providers,
            start_account_link=external_group.start_account_link,
            unlink_provider=external_group.unlink_provider,
            revalidate_external_accounts=external_group.revalidate_external_accounts,
            can_create_library=role_rule_group.can_create_library,
            get_memberships=role_rule_group.get_memberships,
            resolve_library_roles=role_rule_group.resolve_library_roles,
            claim_library=library_group.claim_library,
            drop_library_grants=library_group.drop_library_grants,
            mark_library_private=library_group.mark_library_private,
            list_role_rules=role_rule_group.list_role_rules,
            add_role_rule=role_rule_group.add_role_rule,
            remove_role_rule=role_rule_group.remove_role_rule,
            grant_library_role=library_group.grant_library_role,
            revoke_library_role=library_group.revoke_library_role,
            list_library_grants=library_group.list_library_grants,
            list_library_access_log=library_group.list_library_access_log,
            list_access_log=library_group.list_access_log,
            transfer_library=library_group.transfer_library,
            get_preferences=account_group.get_preferences,
            save_preferences=account_group.save_preferences,
            find_leaderboard_people=account_group.find_leaderboard_people,
        )
