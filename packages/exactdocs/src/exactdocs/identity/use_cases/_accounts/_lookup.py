"""Finding the account an operator names."""

from exactdocs.identity.errors import InvalidUsernameError, UnknownAccountError
from exactdocs.identity.models import Account, AccountId, Username
from exactdocs.identity.ports.driven import AccountRepository


async def _find_account(
    accounts: AccountRepository, *, account_id: str | None, username: str | None
) -> Account:
    """Return the account an operator named, by its id or by its username.

    Args:
        accounts: Where accounts are stored.
        account_id: The account's id, when it is named that way.
        username: The account's username, when it is named that way.

    Returns:
        The account.

    Raises:
        UnknownAccountError: No account has that id or username.
    """
    account: Account | None = None
    if account_id is not None:
        account = await accounts.get_by_id(AccountId(account_id))
    elif username is not None:
        try:
            account = await accounts.get(Username(username))
        except InvalidUsernameError:
            account = None
    if account is None:
        raise UnknownAccountError
    return account
