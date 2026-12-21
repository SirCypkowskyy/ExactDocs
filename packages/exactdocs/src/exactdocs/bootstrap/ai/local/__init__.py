"""Builds the models of ``local`` profiles: fastembed in this process, from the models directory.

This module is light: it imports no fastembed. A model is found by its folder in
``EXACTDOCS_MODELS_DIR`` and the marker ``exactdocs models pull`` writes last, so a missing model
is known at start without importing anything, and its role is turned off there (it is never
downloaded). The first use, or the warm-up at start, imports ``bootstrap/ai/local_sdk.py`` and
loads the model in a worker thread, once per process, from its folder only
(``specific_model_path``, ``local_files_only``). Calls run on two small thread pools: one for
the embedding jobs' document batches, one for what a search waits on (query embeddings,
reranks), so a search never queues behind ingestion. ONNX Runtime gets half the cores per call.
"""

from exactdocs.bootstrap.ai.local._info import LocalModelInfo
from exactdocs.bootstrap.ai.local._markers import model_folder, read_marker
from exactdocs.bootstrap.ai.local._models import LocalModels
from exactdocs.bootstrap.ai.local._pulled_model import PulledModel
from exactdocs.bootstrap.ai.local._threads import onnx_threads

__all__ = [
    "LocalModelInfo",
    "LocalModels",
    "PulledModel",
    "model_folder",
    "onnx_threads",
    "read_marker",
]
