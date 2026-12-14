"""AI models: provider profiles, the pydantic-ai and fastembed SDKs, and what starts them.

- ``endpoint``: a provider profile ready to be called.
- ``models``: retrieval's ``ModelFactory`` port with pydantic-ai, imported only when called.
- ``sdk``: the pydantic-ai side of the ``ModelFactory`` (#241).
- ``runtime``: the validated roles with the local runtime that checked their models.
- ``startup``: validate AI settings and warm the models this process uses.
- ``local``: models of ``local`` profiles, run by fastembed in this process.
- ``local_sdk``: the fastembed side of local models (the ``[local]`` extra).
- ``embedding``: glue between retrieval's AI providers and ingestion's ``embed`` jobs.
- ``hub``: the Hugging Face Hub client behind the instance's proxy, for ``models pull``.
"""
