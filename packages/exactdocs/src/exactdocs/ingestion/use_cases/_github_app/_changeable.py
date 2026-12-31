"""Whether an app may be changed in the web UI."""

from exactdocs.ingestion.errors import GitHubAppReadOnlyError
from exactdocs.ingestion.ports.driven import GitHubApp


async def require_changeable(github_app: GitHubApp, client_id: str) -> None:
    """Refuse to touch the app the server's configuration sets; it would win anyway.

    Args:
        github_app: The instance's GitHub Apps.
        client_id: The app to change.

    Raises:
        GitHubAppReadOnlyError: The configuration sets it.
    """
    if any(app.configured and app.client_id == client_id for app in await github_app.describe()):
        raise GitHubAppReadOnlyError
