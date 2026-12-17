"""Cancel a background job through the REST API."""

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.commands.remote import client
from exactdocs.bootstrap.cli.commands.remote.client import (
    JsonOption,
    TokenOption,
    UrlOption,
)


def jobs_cancel(
    job_id: str,
    *,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Cancel a queued or running job (needs the contributor role on its library).

    A queued job never starts; a running one stops after the step it is running (an embedding
    after the batch in flight), keeping what it finished.

    Args:
        job_id: The job's ID (the web UI and `--json` output show it).
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Cancel the job."""
        async with client.api(url, token) as api:
            await lib.cancel_job(api, job_id, as_json=json_output)

    client.call(work())
