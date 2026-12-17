"""Models commands."""

import sys
from typing import Annotated

from cyclopts import App, Parameter

from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.commands.runtime import build_container, run_local
from exactdocs.bootstrap.cli.constants import (
    EXIT_FAILED,
    EXIT_USAGE,
)
from exactdocs.bootstrap.cli.models_pull import default_models, hub_downloader
from exactdocs.bootstrap.cli.models_pull import pull as pull_models
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.dtos import (
    EmbeddingEstimateOut,
    ModelChecksOut,
)

ai = App(name="ai", help="AI providers and model roles (local: reads this server's settings).")
app.command(ai)


@ai.command(name="check")
def ai_check() -> None:
    """Make one minimal call per configured model role and report latency, model and dimensions.

    Local: reads this server's settings (EXACTDOCS_AI__..., EXACTDOCS_CONFIG_FILE) and the profiles
    stored in its database, so run it where the server runs (in Docker: `docker exec <container>
    exactdocs ai check`). Keys are never printed. Exits 1 when a role fails, 2 when none is set.

    Raises:
        SystemExit: No role is configured, or a role failed.
    """
    checks = run_local(_ai_check(Settings()))
    if not checks.checks:
        sys.stdout.write(
            "No model role is configured: searches use BM25. Set EXACTDOCS_AI__<ROLE>__MODEL "
            "(see docs/decisions/ai-retrieval/configuration.md).\n"
        )
        raise SystemExit(EXIT_USAGE)
    for check in checks.checks:
        role = check.role.value if check.role else "model"
        if check.status == "ok":
            dimensions = f", {check.dimensions} dimensions" if check.dimensions else ""
            sys.stdout.write(
                f"{role}: ok  {check.profile}:{check.model} answered as {check.served_model} "
                f"in {check.latency_ms:.0f} ms{dimensions}\n"
            )
        else:
            sys.stdout.write(f"{role}: error  {check.profile}:{check.model}: {check.error}\n")
    if not checks.ok:
        raise SystemExit(EXIT_FAILED)


async def _ai_check(settings: Settings) -> ModelChecksOut:
    """Check every configured role against the local database's profiles.

    Args:
        settings: The server's settings.

    Returns:
        One check per role that is set.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # migrates first, as `serve` would
        return await container.retrieval.administration.check_roles()


@ai.command(name="estimate")
def ai_estimate() -> None:
    """Print what embedding every version not embedded yet would send and cost, before it starts.

    Local: reads this server's settings and database, so run it where the server runs (in
    Docker: `docker exec <container> exactdocs ai estimate`). Counts the distinct chunks of every
    active version (libraries with AI on) without a vector from the configured embedding model,
    at 4 characters per token, priced with the bundled price list: an estimate. It calls no model
    and no tokenizer. Exits 2 when no embedding model is configured.

    Raises:
        SystemExit: No embedding model is configured.
    """
    estimate = run_local(_ai_estimate(Settings()))
    if estimate.model is None:
        sys.stdout.write(
            "No embedding model is configured: nothing would be embedded. Set "
            "EXACTDOCS_AI__EMBEDDING__MODEL (see docs/decisions/ai-retrieval/configuration.md).\n"
        )
        raise SystemExit(EXIT_USAGE)
    if estimate.estimated_usd is None:
        usd = "unknown USD (the price list does not know this model)"
    else:
        usd = (
            f"{estimate.estimated_usd:.4f} USD estimated "
            f"(at {estimate.usd_per_million_tokens} USD per million tokens)"
        )
    sys.stdout.write(
        f"Embedding with {estimate.model}: {estimate.chunks} chunks of {estimate.versions} "
        f"versions to embed, {estimate.characters} characters, about "
        f"{estimate.estimated_tokens} estimated tokens, {usd}.\n{estimate.note}\n"
    )


async def _ai_estimate(settings: Settings) -> EmbeddingEstimateOut:
    """Estimate the embedding of what the local database has not embedded.

    Args:
        settings: The server's settings.

    Returns:
        The estimate.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # migrates first, as `serve` would
        return await container.retrieval.estimate_embedding()


models = App(
    name="models",
    help="Local models (exactdocs[local]): fetched once by `pull`, never at run time.",
)
app.command(models)


@models.command(name="pull", usage="Usage: exactdocs models pull [MODEL...]")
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
