"""Which folders the agent opened, reported to RepoContext as a file system would."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import (
    ToolCallPart,
)
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.file_system import DirectoryListedEvent, FileReadEvent
from pydantic_ai_harness.repo_context import RepoContext

from exactdocs.retrieval.constants._agents import (
    GUIDANCE_CHUNK_READ,
    GUIDANCE_EXCLUDED_FOLDERS,
    GUIDANCE_FOLDER_READS,
    GUIDANCE_LISTING,
    GUIDANCE_ROOT,
    INSTRUCTION_FILE_NAMES,
)
from exactdocs.retrieval.models import GuidanceFiles


def _folder_of_listing(prefix: object) -> str | None:
    """Name the folder ``list_articles`` opened, relative to the root.

    Args:
        prefix: Its ``prefix`` argument.

    Returns:
        The folder (``.`` for the root), or ``None`` for an argument that is not text.
    """
    if not isinstance(prefix, str):
        return None
    return prefix.strip("/") or "."


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- capability base
class Traversals(AbstractCapability[object]):
    """Tells RepoContext which folders the agent opened, as the harness's filesystem would.

    After a read tool returns (inside ``run_code`` too), it emits ``DirectoryListedEvent`` for
    ``list_articles(prefix)`` and ``FileReadEvent`` for an article an outline, an article or a
    chunk read found. Paths are relative to the workspace root; RepoContext ignores any that
    leads out of it. With ``skip_root`` (a trusted library) the root is not reported: its file
    is in the system instructions already.
    """

    skip_root: bool = False
    """Do not report the root (its file is autoloaded)."""

    async def after_tool_execute(
        self,
        ctx: RunContext[object],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: dict[str, object],
        result: object,
    ) -> object:
        """Report the folder the read opened, then hand the result on unchanged.

        Args:
            ctx: The run.
            call: The tool call.
            tool_def: The tool's definition.
            args: Its validated arguments.
            result: What it returned.

        Returns:
            ``result``.
        """
        del tool_def
        if call.tool_name == GUIDANCE_LISTING and isinstance(result, Sequence) and result:
            folder = _folder_of_listing(args.get("prefix", ""))
            if folder is not None and not (self.skip_root and folder == "."):
                event = DirectoryListedEvent(
                    path=folder, root_dir=GUIDANCE_ROOT, entry_count=len(result)
                )
                await ctx.emit(event)
            return result
        path = self._article(call.tool_name, args, result)
        if path is not None and not (self.skip_root and "/" not in path.strip("/")):
            await ctx.emit(FileReadEvent(path=path, root_dir=GUIDANCE_ROOT, content_hash=""))
        return result

    @staticmethod
    def _article(tool: str, args: Mapping[str, object], result: object) -> str | None:
        """Name the article a read found.

        Args:
            tool: The read tool.
            args: Its arguments.
            result: What it returned.

        Returns:
            The article's path, or ``None`` when the read found none (or named no article).
        """
        if not isinstance(result, Mapping) or not result.get("found"):
            return None
        if tool in GUIDANCE_FOLDER_READS:
            found = args.get(GUIDANCE_FOLDER_READS[tool])
        elif tool == GUIDANCE_CHUNK_READ:
            found = result.get("article_path")
        else:
            return None
        return found if isinstance(found, str) and found else None


def guidance_capabilities(guidance: GuidanceFiles) -> list[AbstractCapability[object]]:
    """The capabilities that give a run its repo guidance.

    Args:
        guidance: The searched manifest's files.

    Returns:
        RepoContext (nested notes on the user channel; the root's file as system instructions
        only for a trusted library; no inventory tool, the default) and ``Traversals``.
    """
    return [
        RepoContext(
            filenames=INSTRUCTION_FILE_NAMES,
            autoload_instructions=guidance.trusted,
            walk_up=None,  # /repo is the whole repository: nothing above it to look for
            nested_traversal=True,
            nested_inject="contents",
            nested_exclude=GUIDANCE_EXCLUDED_FOLDERS,
        ),
        Traversals(skip_root=guidance.trusted),
    ]
