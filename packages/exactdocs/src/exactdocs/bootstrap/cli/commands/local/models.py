"""Download the configured local models."""

import sys
from typing import Annotated

from cyclopts import Parameter

from exactdocs.bootstrap.cli.constants import EXIT_FAILED
from exactdocs.bootstrap.cli.models_pull import default_models, hub_downloader
from exactdocs.bootstrap.cli.models_pull import pull as pull_models
from exactdocs.bootstrap.settings import Settings


def models_pull(
    *model: Annotated[
        str,
        Parameter(
            name="MODEL",
            help="fastembed embedding models or cross-encoders, e.g. BAAI/bge-small-en-v1.5 "
            "(default: BAAI/bge-small-en-v1.5 and Xenova/ms-marco-MiniLM-L-6-v2).",
        ),
    ],
) -> None:
    """Download local models from the Hugging Face Hub into EXACTDOCS_MODELS_DIR.

    The only command that contacts the Hub: the server loads `local` profiles' models from that
    directory (default: `models` in the data directory) and never downloads one. Run it where
    the server runs, then set a profile of kind `local` and a role on it:
    `EXACTDOCS_AI__PROVIDERS__LOCAL__KIND=local`,
    `EXACTDOCS_AI__EMBEDDING__MODEL=local:BAAI/bge-small-en-v1.5`. A model already there is
    skipped without contacting the Hub. Needs the [local] extra. Exits 1 when a model could not
    be pulled.

    Args:
        model: fastembed embedding models or cross-encoders (default: the two defaults).

    Raises:
        SystemExit: A model could not be pulled.
    """
    settings = Settings()
    try:
        network = settings.outbound()
    except ValueError as error:
        message = f"exactdocs: {error}"
        raise SystemExit(message) from None
    models_dir = settings.effective_models_dir
    failed = False
    names = model or default_models()
    for outcome in pull_models(names, models_dir, download=hub_downloader(network)):
        status = "ok" if outcome.ok else "error"
        sys.stdout.write(f"{outcome.model}: {status}  {outcome.message}\n")
        failed = failed or not outcome.ok
    if failed:
        raise SystemExit(EXIT_FAILED)
