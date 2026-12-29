"""Repo guidance for the agentic explorer (RET-08): harness Repo Context over stored files.

Loaded by ``ai_explorer_sdk`` only, so only once an agentic search runs. A library's
``AGENTS.md`` / ``CLAUDE.md`` files are kept with each version's manifest in the database; a run
gets the files of the manifest it searches (``GuidanceFiles``, already bounded and with every
``<context>`` tag defused) as a **read-only workspace** that holds those files and nothing else:
no checkout, no host path, no command. Harness ``RepoContext`` reads them from it:

- **nested traversal** (always): when the agent opens a folder (lists it, or reads an article or
  a chunk in it), that folder's file, and each one above it not yet seen, is enqueued as a
  **user-channel** note, inside a ``<pyai:data kind="repo_context.context_file">`` block, never
  as system instructions: the workspace marks it as nobody's authority (``guidance_workspace``);
- **walk-up autoload** (only for a trusted library): the root's file becomes part of the system
  instructions too.

The read tools are not file tools, so ``Traversals`` emits the harness's ``DirectoryListedEvent``
/ ``FileReadEvent`` after each read the way ``FileSystem`` would; RepoContext listens for them.
Nothing here can add a tool, change a limit or reach another version: the tools, the browser and
the bounds are fixed before the run, and the workspace only answers for the files it was given.
"""

from exactdocs.retrieval.adapters.driven.ai_guidance_sdk._traversals import guidance_capabilities
from exactdocs.retrieval.adapters.driven.ai_guidance_sdk._usage_floor import UsageFloor
from exactdocs.retrieval.adapters.driven.ai_guidance_sdk._workspace import (
    GuidanceBackend,
    guidance_workspace,
)

__all__ = [
    "GuidanceBackend",
    "UsageFloor",
    "guidance_capabilities",
    "guidance_workspace",
]
