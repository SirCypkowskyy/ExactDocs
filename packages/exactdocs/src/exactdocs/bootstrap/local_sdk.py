"""The fastembed side of local models (the ``[local]`` extra): imported only once one is used.

Every model loads from its own folder in ``EXACTDOCS_MODELS_DIR`` (``specific_model_path``,
``local_files_only``): fastembed 0.9.1 returns that folder before any Hub code runs, so loading
never reaches the Hugging Face Hub (``HF_HUB_OFFLINE`` is not needed, and not set; the
socket-blocked tests prove it). ``exactdocs models pull`` uses the same model
lists to know which files to fetch; it is the only command that downloads. Cross-encoders
fastembed does not list (``CUSTOM_CROSS_ENCODERS``) are added to its list on import.
"""

import importlib
from pathlib import Path

from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource
from fastembed.rerank.cross_encoder import TextCrossEncoder
from fastembed.rerank.cross_encoder.onnx_text_cross_encoder import OnnxTextCrossEncoder

from exactdocs.bootstrap.constants import CROSS_ENCODER_MAX_TOKENS, CUSTOM_CROSS_ENCODERS
from exactdocs.bootstrap.local_models import LocalModelInfo
from exactdocs.retrieval.constants import LOCAL_MODEL_ERRORS
from exactdocs.retrieval.models import ModelRole

_listed = {str(m["model"]).lower() for m in TextCrossEncoder.list_supported_models()}
for _model, (_repository, _file, _size) in CUSTOM_CROSS_ENCODERS.items():
    if _model.lower() not in _listed:  # a newer fastembed may list it itself
        TextCrossEncoder.add_custom_model(
            _model, ModelSource(hf=_repository), model_file=_file, size_in_gb=_size
        )


def errors() -> tuple[type[Exception], ...]:
    """Name what loading or calling a model raises.

    Returns:
        The tokenizer's and Python's errors, and ONNX Runtime's (which derive from
        ``Exception`` only).
    """
    native = importlib.import_module("onnxruntime.capi.onnxruntime_pybind11_state")
    found = (getattr(native, n) for n in dir(native))
    onnx = tuple(e for e in found if isinstance(e, type) and issubclass(e, Exception))
    return (*LOCAL_MODEL_ERRORS, KeyError, *onnx)


def describe(model: str) -> LocalModelInfo | None:
    """Look a model up in fastembed's lists (custom models registered in this process too).

    Args:
        model: The model's name, any letter case.

    Returns:
        What fastembed knows of it, or ``None`` when it is neither an embedding model nor a
        cross-encoder fastembed supports.
    """
    lists = (
        (ModelRole.EMBEDDING, TextEmbedding.list_supported_models()),
        (ModelRole.RERANKER, TextCrossEncoder.list_supported_models()),
    )
    for role, entries in lists:
        for entry in entries:
            if str(entry["model"]).lower() != model.lower():
                continue
            sources = entry.get("sources") or {}
            files = (str(entry["model_file"]), *(str(f) for f in entry.get("additional_files", [])))
            dimensions = entry.get("dim")
            return LocalModelInfo(
                model=str(entry["model"]),
                role=role,
                repository=sources.get("hf"),
                files=files,
                dimensions=int(dimensions) if dimensions is not None else None,
                size_mb=round(float(entry.get("size_in_GB") or 0) * 1000),
            )
    return None


def load_embedding(
    model: str, folder: Path, cache_dir: Path, *, threads: int, arena: bool
) -> TextEmbedding:
    """Load an embedding model from its folder, offline.

    Args:
        model: Its name, as fastembed lists it.
        folder: Its folder in the models directory.
        cache_dir: The models directory (fastembed requires one; nothing is written to it).
        threads: ONNX Runtime's threads per call.
        arena: Keep ONNX Runtime's CPU memory arena.

    Returns:
        The model, its ONNX session open.
    """
    return TextEmbedding(
        model,
        cache_dir=str(cache_dir),
        specific_model_path=str(folder),
        local_files_only=True,
        threads=threads,
        enable_cpu_mem_arena=arena,
    )


def load_cross_encoder(
    model: str, folder: Path, cache_dir: Path, *, threads: int, arena: bool
) -> TextCrossEncoder:
    """Load a cross-encoder from its folder, offline.

    Args:
        model: Its name, as fastembed lists it.
        folder: Its folder in the models directory.
        cache_dir: The models directory (fastembed requires one; nothing is written to it).
        threads: ONNX Runtime's threads per call.
        arena: Keep ONNX Runtime's CPU memory arena.

    Returns:
        The model, its ONNX session open, reading at most ``CROSS_ENCODER_MAX_TOKENS`` tokens.

    Raises:
        TypeError: The window cannot be capped (fastembed changed); the model is not served.
    """
    loaded = TextCrossEncoder(
        model,
        cache_dir=str(cache_dir),
        specific_model_path=str(folder),
        local_files_only=True,
        threads=threads,
        enable_cpu_mem_arena=arena,
    )
    window = {k.lower(): v for k, v in CROSS_ENCODER_MAX_TOKENS.items()}.get(model.lower())
    if window is not None:
        onnx = loaded.model
        if not isinstance(onnx, OnnxTextCrossEncoder) or onnx.tokenizer is None:
            raise TypeError(type(onnx).__name__)  # a fastembed that changed: refused at load
        onnx.tokenizer.enable_truncation(max_length=window)
    return loaded
