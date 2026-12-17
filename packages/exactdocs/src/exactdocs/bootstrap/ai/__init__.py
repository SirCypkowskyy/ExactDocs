"""AI models: provider profiles, the pydantic-ai and fastembed SDKs, and the local runtime.

- ``endpoint``: a provider profile ready to be called.
- ``models``: retrieval's ``ModelFactory`` port with pydantic-ai, imported only when called.
- ``models_sdk``: the pydantic-ai side of the ``ModelFactory`` (#241).
- ``runtime``: the validated roles with the local runtime that checked their models.
- ``local``: models of ``local`` profiles, run by fastembed in this process.
- ``local_sdk``: the fastembed side of local models (the ``[local]`` extra).
- ``hub``: the Hugging Face Hub client behind the instance's proxy, for ``models pull``.
- ``stand_ins``: what tests and the eval suite put in place of retrieval's AI adapters.
"""
