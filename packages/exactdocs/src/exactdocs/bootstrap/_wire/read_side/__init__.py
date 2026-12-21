"""The catalog and retrieval modules the server and read-only MCP tools share.

- ``_modules``: ``ReadSide``, which builds both, with the index adapters and the AI startup.
- ``_retrieval_inputs``: the records ``RetrievalModule.build`` takes, one function per record.

The second sits here rather than beside ``_wire`` (#922): it reads ``_wire``'s AI startup,
catalog access and generation, and ``_wire`` reads it, so apart they were two packages in a loop.
"""

from exactdocs.bootstrap._wire.read_side._modules import ReadSide

__all__ = ["ReadSide"]
