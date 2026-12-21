"""How many ONNX Runtime threads one call of a local model gets."""

import os


def onnx_threads() -> int:
    """Name the ONNX Runtime threads of one call: half the cores, at least one.

    Up to three calls may run at once: one document batch (``LOCAL_DOCUMENT_WORKERS``) and two
    search calls, query embeddings or reranks (``LOCAL_QUERY_WORKERS``). Fully loaded they ask
    for one and a half times the cores, which the OS shares out; a search alone gets half of them
    and never waits behind a batch.

    Returns:
        The threads.
    """
    return max(1, (os.cpu_count() or 2) // 2)
