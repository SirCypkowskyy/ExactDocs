"""The ledger as the harness's ``BatchSpendStore``, and the limits of every LLM step (``[ai]``).

LLM agents (HyDE, the judge, the agentic explorer) are limited by the harness ``SpendLimits``
capability over ``LedgerSpendStore``: the same ``retrieval_ai_spend`` rows embedding and rerank
calls write to. The harness builds its keys with private helpers (``store_key`` and ``bucket``
in ``pydantic_ai_harness/spend_limits/_budget.py``); ``ledger_key`` parses the key it hands over
into the ledger's own ``SpendKey`` instead of importing them, and a contract test pins the 0.73.0
format.

Imported only by the code that runs an agent, so a process with no LLM configured never loads
pydantic-ai.
"""

from exactdocs.retrieval.adapters.driven.harness_spend._limits import AgentLimits, agent_limits
from exactdocs.retrieval.adapters.driven.harness_spend._store import LedgerSpendStore, ledger_key

__all__ = [
    "AgentLimits",
    "LedgerSpendStore",
    "agent_limits",
    "ledger_key",
]
