"""Routes of the sources file."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends

from exactdocs.ingestion.dtos import (
    AppliedSources,
    ApplySourcesCommand,
    PlanSourcesCommand,
    SourcesPlanOut,
    sources_json_schema,
)
from exactdocs.ingestion.ports.driving import ApplySources, PlanSources


def sources_router(
    *,
    plan_sources: PlanSources,
    apply_sources: ApplySources,
    require_operator: Callable[..., Awaitable[object]],
) -> APIRouter:
    """Build the routes of the sources file (`exactdocs.sources.yaml`, TEAM-02): operators only.

    Args:
        plan_sources: Compares a sources file with the instance.
        apply_sources: Applies it.
        require_operator: Refuses (403) a caller that is not an operator.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"], dependencies=[Depends(require_operator)])

    @router.get("/sources/schema", name="get_sources_schema")
    async def schema() -> dict[str, object]:
        """Return the JSON Schema of `exactdocs.sources.yaml` (also in `docs/schemas/`).

        Returns:
            The schema.
        """
        return sources_json_schema()

    @router.post("/sources/plan", name="plan_sources")
    async def plan(command: PlanSourcesCommand) -> SourcesPlanOut:
        """Compare a sources file (sent as JSON) with the instance; nothing is written or queued.

        `create` lists the declared libraries that do not exist; `update`, per library, each
        managed setting that changes, the refs to add, the scheduled-check change, the job the
        settings change queues and the `manual` versions the file does not declare; `unchanged`
        and `undeclared` the rest. A setting an entry leaves out is not managed. `errors` lists
        entries apply leaves alone (`source_mismatch`: the ID exists with another URL). The git
        remote is not asked: a ref that does not exist fails at apply. 422 for an invalid file.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        return await plan_sources(command)

    @router.post("/sources/apply", name="apply_sources")
    async def apply(command: ApplySourcesCommand) -> AppliedSources:
        """Plan again, then create, update and (only with `prune`) remove, library by library.

        A created library imports its first ref, then its other refs are added, then its
        scheduled check is set. Settings are written only when they change, so applying the
        same file again (even while its imports run) writes nothing. One library failing does
        not stop the others: its outcome has `error`. Without `prune` nothing is removed.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan and what was done per library.
        """
        return await apply_sources(command)

    return router
