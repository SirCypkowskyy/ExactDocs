"""Loads the models of ``local`` profiles once per process, and runs them on two thread pools."""

import importlib
import importlib.util
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Literal, NoReturn

from exactdocs.bootstrap.ai.constants import (
    LOCAL_DOCUMENT_WORKERS,
    LOCAL_EXTRA,
    LOCAL_MEMORY_ARENA,
    LOCAL_MODULES,
    LOCAL_QUERY_WORKERS,
    LOCAL_SDK_MODULE,
    PINNED_MODEL_REVISIONS,
)
from exactdocs.bootstrap.ai.local._markers import model_folder, read_marker
from exactdocs.bootstrap.ai.local._threads import onnx_threads
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ProviderProfile

logger = logging.getLogger(__name__)


def _installed(module: str) -> bool:
    """Tell whether a module could be imported, without importing it.

    Args:
        module: The module name.

    Returns:
        True when it is installed.
    """
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        return False


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalModelLoader:
    """What ``LocalModels`` builds on: the models directory, the loaded models and the pools."""

    models_dir: Path
    """``EXACTDOCS_MODELS_DIR``: where ``exactdocs models pull`` stored the models."""
    _loaded: dict[tuple[ModelRole, str], object] = field(
        default_factory=dict, init=False, repr=False
    )
    """The models loaded so far, by role and lower-cased name: each once per process."""
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    """One load at a time (two first calls never load a model twice); taken in worker threads
    only, never on the event loop."""
    _pools: dict[str, ThreadPoolExecutor] = field(default_factory=dict, init=False, repr=False)
    """The ``documents`` and ``queries`` pools, made at first use and shut down by ``close``."""

    def unsupported(self, profile: ProviderProfile) -> str | None:
        """Say why this installation cannot run local models (fastembed is not installed).

        Args:
            profile: The profile.

        Returns:
            What to install, or ``None``.
        """
        del profile
        return None if all(_installed(m) for m in LOCAL_MODULES) else LOCAL_EXTRA

    def missing(self, model: str, role: ModelRole) -> str | None:
        """Say why a model cannot serve a role from the models directory, reading only its marker.

        Args:
            model: The model's name.
            role: ``embedding`` or ``reranker``.

        Returns:
            Why not (naming ``exactdocs models pull``), or ``None`` when it was pulled for it.
        """
        if role not in {ModelRole.EMBEDDING, ModelRole.RERANKER}:
            return f"a local profile runs embedding and reranker models only, not {role.value}"
        try:
            folder = model_folder(self.models_dir, model)
        except ValueError as error:
            return str(error)
        pulled = read_marker(folder)
        if pulled is None:
            return (
                f"model {model} is not in {self.models_dir}: run `exactdocs models pull {model}` "
                "where the server runs (models are never downloaded at run time)"
            )
        if pulled.role is not role:
            return f"{model} was pulled for the {pulled.role.value} role, not the {role.value} role"
        pinned = PINNED_MODEL_REVISIONS.get(pulled.model)
        if pinned is not None and pulled.revision != pinned:
            return (
                f"model {model} in {self.models_dir} was pulled at revision "
                f"{pulled.revision or 'unknown'}, not the pinned {pinned}: run "
                f"`exactdocs models pull {model}` again"
            )
        return None

    def _refuse(self, profile: ProviderProfile, reason: str) -> NoReturn:
        """Refuse to build a model.

        Args:
            profile: The profile.
            reason: Why.

        Raises:
            ProviderUnsupportedError: Always.
        """
        raise ProviderUnsupportedError(profile.name, reason)

    def _pool(self, kind: Literal["documents", "queries"]) -> ThreadPoolExecutor:
        """Return one of the two pools, made at first use.

        No lock: a pool starts no thread before its first call, so one made twice by a race is
        dropped unused.

        Args:
            kind: Which of the two pools: the one for documents or the one for queries.

        Returns:
            The pool.
        """
        pool = self._pools.get(kind)
        if pool is None:
            workers = LOCAL_DOCUMENT_WORKERS if kind == "documents" else LOCAL_QUERY_WORKERS
            made = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"local-{kind}")
            pool = self._pools.setdefault(kind, made)
        return pool

    def close(self) -> None:
        """Shut both pools down, dropping queued calls (``Container.running`` ends with it).

        A call already running finishes in its thread; the next use makes new pools.
        """
        while self._pools:
            _, pool = self._pools.popitem()
            pool.shutdown(wait=False, cancel_futures=True)

    def _sdk(self) -> ModuleType:
        """Import fastembed's side (in a worker thread the first time: it takes a second or two).

        Returns:
            ``exactdocs.bootstrap.ai.local_sdk``.
        """
        loaded = sys.modules.get(LOCAL_SDK_MODULE)
        if loaded is not None:
            return loaded
        return importlib.import_module(LOCAL_SDK_MODULE)

    def _load(self, profile: ProviderProfile, role: ModelRole, model: str) -> object:
        """Load a model once per process (blocking: called in a worker thread).

        Args:
            profile: The profile.
            role: ``embedding`` or ``reranker``.
            model: The model's name.

        Returns:
            The loaded fastembed model.

        The refusals (``ProviderUnsupportedError``: fastembed is missing, the model was not
        pulled for this role, or it cannot be loaded) come from ``_refuse``.
        """
        if (reason := self.unsupported(profile) or self.missing(model, role)) is not None:
            self._refuse(profile, reason)
        key = (role, model.lower())
        with self._lock:
            if key in self._loaded:
                return self._loaded[key]
            started = time.perf_counter()
            sdk = self._sdk()
            folder = model_folder(self.models_dir, model)
            if sdk.describe(model) is None:
                self._refuse(profile, f"fastembed supports no model named {model!r}")
            load = sdk.load_embedding if role is ModelRole.EMBEDDING else sdk.load_cross_encoder
            try:
                loaded = load(
                    model,
                    folder,
                    self.models_dir,
                    threads=onnx_threads(),
                    arena=LOCAL_MEMORY_ARENA,
                )
            except sdk.errors() as error:  # a file missing or damaged, ONNX Runtime refusing it
                reason = f"model {model} in {folder} cannot be loaded ({type(error).__name__})"
                self._refuse(profile, f"{reason}: run `exactdocs models pull {model}` again")
            self._loaded[key] = loaded
        logger.info(
            "Local %s model %s loaded in %.1fs", role.value, model, time.perf_counter() - started
        )
        return loaded
