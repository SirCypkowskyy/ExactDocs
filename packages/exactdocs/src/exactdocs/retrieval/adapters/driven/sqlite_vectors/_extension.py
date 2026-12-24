"""Finding sqlite-vec's loadable extension and loading it into one connection."""

import importlib
import sqlite3

import aiosqlite

from exactdocs.retrieval.constants._indexes._vectors import (
    SQLITE_VEC_MODULE,
)
from exactdocs.retrieval.errors import (
    VectorStoreUnavailableError,
)


def sqlite_vec_path() -> str:
    """Find sqlite-vec's loadable extension, importing its package (``[ai]`` extra) only now.

    Returns:
        The path ``load_extension`` takes.
    """
    return importlib.import_module(SQLITE_VEC_MODULE).loadable_path()


async def load_extension(driver: aiosqlite.Connection | None, path: str) -> None:
    """Load an extension into an aiosqlite connection, allowing it only for this call.

    Args:
        driver: The aiosqlite connection under SQLAlchemy's adapter.
        path: The extension's path.

    Raises:
        VectorStoreUnavailableError: This Python cannot load extensions, or this one.
    """
    if driver is None:
        raise VectorStoreUnavailableError
    try:
        await driver.enable_load_extension(value=True)
    except (AttributeError, sqlite3.Error) as exc:  # built without loadable extensions
        raise VectorStoreUnavailableError from exc
    try:
        await driver.load_extension(path)
    except sqlite3.Error as exc:
        raise VectorStoreUnavailableError from exc
    finally:
        await driver.enable_load_extension(value=False)
