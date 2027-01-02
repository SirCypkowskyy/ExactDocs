"""Reading with an issued token, and making sure the library's own repository was read."""

from collections.abc import Awaitable, Callable

from exactdocs.ingestion.constants._secrets import READ_ATTEMPTS
from exactdocs.ingestion.errors import (
    GitHubUnavailableError,
    NotAGitRepositoryError,
    RepositoryAuthRequiredError,
)
from exactdocs.ingestion.models import Credential, GitHubAppAccess, RepositoryUrl
from exactdocs.ingestion.ports.driven import GitHubApp


async def confirmed_read[T](
    app: GitHubApp,
    repository: RepositoryUrl,
    credential: Credential | None,
    run: Callable[[RepositoryUrl, Credential | None], Awaitable[T]],
) -> T:
    """Run git; with the app, return its result once GitHub confirms the address it read.

    A successful read proves nothing by itself. Git sends a token only when the host asks for
    one, and a public repository never asks: one that took the name of a renamed repository
    would be read in its place. So GitHub is asked afterwards which repository is at
    that address, with the same token: a large import reads too often for a new one each time.

    Args:
        app: Issues the tokens.
        repository: The library's repository.
        credential: The library's credential; any other than the app's is used as it is.
        run: Runs git on an address with a credential.

    Returns:
        What ``run`` returned for the address that is confirmed.

    Raises:
        NotAGitRepositoryError: The host found nothing there, also with a new token.
        RepositoryAuthRequiredError: The host refused the new token too.
        GitHubUnavailableError: The repository moved during every attempt.
    """
    if not isinstance(credential, GitHubAppAccess):
        return await run(repository, credential)
    issued = await app.issue(repository, credential)
    for attempt in range(1, READ_ATTEMPTS + 1):
        try:
            result = await run(issued.repository, issued.token)
        except RepositoryAuthRequiredError, NotAGitRepositoryError:
            if attempt == READ_ATTEMPTS:
                raise
        else:
            if await app.confirm(issued, credential):
                return result
        # GitHub now says what is wrong or where the repository is, or a new token works.
        issued = await app.issue(repository, credential, fresh=True)
    raise GitHubUnavailableError
