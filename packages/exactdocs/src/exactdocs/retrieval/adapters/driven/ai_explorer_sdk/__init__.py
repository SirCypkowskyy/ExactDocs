"""The pydantic-ai side of ``ai_explorer``: loaded only once an agentic search runs (RET-04).

The agent runs in harness **Code Mode**: its only model-visible tool is ``run_code``, and the
read tools (``list_articles``, ``article_outline``, ``read_article``, ``read_chunk``,
``search_docs``) are functions with typed returns that exist only inside its Monty sandbox
(never IPython). They read through the ``DocsBrowser`` the agent gets as ``deps``, bound to the
one version searched: no tool argument names a library or a version.

A run is bounded by ``UsageLimits`` (tool calls, ``run_code`` included, requests and tokens),
Code Mode's ``max_tool_calls`` per snippet, Monty's resource limits, and the harness
``SpendLimits`` over the spend ledger (#95). Passing any of them ends the run: a Monty limit that
Code Mode would hand back to the model as a retry ends it too (``RunEnders``). So does a read that
fails on the host: its error is recorded by class and the sandbox sees only ``READ_FAILED``, so no
SQL, DSN or path reaches the model, a result or a span.

Guardrails (#99). The harness 0.60.0 had no loop detection (``DetectLoops`` came in 0.69.0, not used
here), so ``RunEnders`` is ours: the same call (tool name and a hash of its arguments, ``run_code``
or a read inside it) made ``max_repeated_calls`` times (3 by default) ends the run
(``agent_loop_detected``); a read call that repeats, and every read after it, sees only
``REPEATED_CALL``. The harness ``OutputGuardrail`` checks the answer: a pick the browser does not
``admit`` (another version's, one the tag filter excludes, a made-up ID) is removed before the
answer leaves the agent, and only the count is logged.

Telemetry: the model is instrumented with ``include_content=False`` (the factory's, or ours when
it is not), so the agent run, each model request and each tool call get a span without prompts,
answers or tool arguments; the read tools' spans nest inside ``run_code``'s. Token usage goes to
the global meter (``gen_ai.client.token.usage``).
"""

from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._agent import (
    code_mode,
    explore,
    instrumented,
)
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._reads import Reads, attempt, guarded
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._results import (
    ArticleItem,
    ArticleOutlineResult,
    ChunkRead,
)
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._run_enders import (
    HostFailureError,
    RunEnders,
    stop_reason,
    stopping_errors,
)
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._tools import outline_headings

__all__ = [
    "ArticleItem",
    "ArticleOutlineResult",
    "ChunkRead",
    "HostFailureError",
    "Reads",
    "RunEnders",
    "attempt",
    "code_mode",
    "explore",
    "guarded",
    "instrumented",
    "outline_headings",
    "stop_reason",
    "stopping_errors",
]
