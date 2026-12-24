"""The pydantic-ai side of ``ai_answerer``: loaded only once a question is answered (#428).

The answering agent is the explorer's sibling (``ai_explorer_sdk``) and shares its run control:
harness **Code Mode** with ``run_code`` as the only model-visible tool, the read tools inside the
Monty sandbox only, ``UsageLimits`` (tool calls, requests, tokens), Monty's resource limits, the
harness ``SpendLimits``, ``RunEnders`` (loops, tripped limits, failed reads) and a model
instrumented without content. Its read tools take a library, but only one of the question's
scope: the ``LibrariesBrowser`` it gets as ``deps`` answers nothing for another.

It answers in Markdown with its sources (library, chunk ID, an optional quote and a reason). The
harness ``OutputGuardrail`` keeps only the citations the browser ``admit``s; only their count is
logged. A run that stops returns what it used and why, never raises for it.
"""

from exactdocs.retrieval.adapters.driven.ai_answerer_sdk._agent import answer

__all__ = [
    "answer",
]
