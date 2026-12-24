"""The signed-in account: its password, its providers and its interface preferences."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from exactdocs.identity.adapters.driving.http._callers import CurrentCaller, client_address
from exactdocs.identity.constants import (
    CHANGE_PASSWORD_DESCRIPTION,
    LINK_PROVIDER_DESCRIPTION,
    SESSION_COOKIE,
    SIGN_IN_COOKIE,
    SIGN_IN_COOKIE_PATH,
    UNLINK_PROVIDER_DESCRIPTION,
)
from exactdocs.identity.constants._http import _THROTTLED
from exactdocs.identity.dtos import (
    AccountLinkStart,
    AccountPreferences,
    AccountProviders,
    AccountSummary,
    ChangePasswordCommand,
    GetPreferencesQuery,
    InterfacePreferences,
    SavePreferencesCommand,
    StartAccountLinkCommand,
    StartAccountLinkRequest,
)
from exactdocs.identity.ports.driving import (
    ChangePassword,
    GetPreferences,
    ListAccountProviders,
    SavePreferences,
    StartAccountLink,
    UnlinkProvider,
)


def build_account_router(
    *,
    change_password: ChangePassword,
    list_account_providers: ListAccountProviders,
    start_account_link: StartAccountLink,
    unlink_provider: UnlinkProvider,
    session_caller: CurrentCaller,
    secure_cookies: bool,
) -> APIRouter:
    """Expose ``/account``: what a signed-in person does with their own account.

    Every route needs a signed-in session (an API token is refused with 401, as for ``/tokens``:
    a leaked token must not change the password of the account it acts as, nor link an identity
    that signs in as it).

    Args:
        change_password: The driving port that changes the caller's own password.
        list_account_providers: The driving port that lists the caller's sign-in providers.
        start_account_link: The driving port that starts linking a provider.
        unlink_provider: The driving port that unlinks a provider.
        session_caller: The dependency that requires a signed-in session.
        secure_cookies: Whether the link's binding cookie is always ``Secure``.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"], dependencies=[Depends(session_caller)])
    caller = Annotated[AccountSummary, Depends(session_caller)]

    @router.get("/account/providers")
    async def get_providers(account: caller) -> AccountProviders:
        """List the signed-in account's ways to sign in: its password and every provider.

        Each configured provider says whether an identity of it is linked and whether it may
        be linked or unlinked now; an identity of a provider no longer configured is listed
        last, to be unlinked.

        Args:
            account: The signed-in account.

        Returns:
            Whether the account has a password, and its providers.
        """
        return await list_account_providers(account)

    @router.post("/account/providers/{provider}/link", description=LINK_PROVIDER_DESCRIPTION)
    async def link_provider(
        provider: str,
        account: caller,
        request: Request,
        response: Response,
        body: StartAccountLinkRequest | None = None,
    ) -> AccountLinkStart:
        """Start linking an identity of a provider to the signed-in account.

        Args:
            provider: The provider's name.
            account: The signed-in account.
            request: The HTTP request, for the session cookie and the scheme.
            response: The HTTP response, for the binding cookie.
            body: Where to come back to (default: Account settings).

        Returns:
            Where the browser goes next.
        """
        command = StartAccountLinkCommand(
            provider=provider, return_to=None if body is None else body.return_to
        )
        begun = await start_account_link(account, command, request.cookies.get(SESSION_COOKIE))
        response.headers["Cache-Control"] = "no-store"
        response.set_cookie(
            SIGN_IN_COOKIE,
            begun.binding.get_secret_value(),
            max_age=begun.max_age,
            path=SIGN_IN_COOKIE_PATH,
            httponly=True,
            samesite="lax",
            secure=secure_cookies or request.url.scheme == "https",
        )
        return AccountLinkStart(redirect_url=begun.redirect_url)

    @router.delete("/account/providers/{provider}", description=UNLINK_PROVIDER_DESCRIPTION)
    async def delete_provider(provider: str, account: caller) -> AccountProviders:
        """Unlink the signed-in account's identity of a provider.

        Args:
            provider: The provider's name.
            account: The signed-in account.

        Returns:
            The account's providers afterwards.
        """
        return await unlink_provider(account, provider)

    @router.put(
        "/account/password",
        status_code=204,
        responses=_THROTTLED,
        description=CHANGE_PASSWORD_DESCRIPTION,
    )
    async def put_password(
        command: ChangePasswordCommand, account: caller, request: Request
    ) -> None:
        """Change the signed-in account's own password.

        Args:
            command: The current password and the new one.
            account: The signed-in account.
            request: The HTTP request, for the session cookie and the client address.
        """
        await change_password(
            account,
            command,
            session_token=request.cookies.get(SESSION_COOKIE),
            client=client_address(request),
        )

    return router


def build_preferences_router(
    *,
    get_preferences: GetPreferences,
    save_preferences: SavePreferences,
    caller: CurrentCaller,
) -> APIRouter:
    """Expose ``/account/preferences``: the caller's interface preferences.

    A session or an API token may call them: a token acts as its account, as on the library
    routes. Each account has its own; nobody reads or saves another's.

    Args:
        get_preferences: The driving port that reads an account's preferences.
        save_preferences: The driving port that saves them.
        caller: The dependency that names the calling account.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"], dependencies=[Depends(caller)])
    account = Annotated[AccountSummary, Depends(caller)]

    @router.get("/account/preferences", name="get_account_preferences")
    async def get_account_preferences(who: account) -> AccountPreferences:
        """Return the caller's interface preferences.

        `saved` is `false` while the account never saved any: `preferences` then holds the
        defaults, and a browser signing in keeps the preferences it already applies (and saves
        them). Once `saved` is `true`, the account's preferences win over a browser's.

        Args:
            who: The caller.

        Returns:
            The preferences, and whether the account saved them.
        """
        return await get_preferences(GetPreferencesQuery(account_id=who.id))

    @router.put("/account/preferences", name="save_account_preferences")
    async def save_account_preferences(
        preferences: InterfacePreferences, who: account
    ) -> AccountPreferences:
        """Save the caller's interface preferences, replacing the ones it had.

        Every preference is required. An unknown key or a value the interface does not offer is
        a 422 `validation_error` naming the field, and nothing is saved.

        Args:
            preferences: The new preferences.
            who: The caller.

        Returns:
            The preferences as saved (`saved` is `true`).
        """
        return await save_preferences(
            SavePreferencesCommand(account_id=who.id, preferences=preferences)
        )

    return router
