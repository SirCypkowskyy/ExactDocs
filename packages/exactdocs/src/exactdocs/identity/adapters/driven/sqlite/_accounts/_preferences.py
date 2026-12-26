"""Each account's interface preferences, one JSON object per account."""

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import Table, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._tables import account_preferences
from exactdocs.identity.constants import ACCOUNTS_PER_QUERY, TEXT_SCALES
from exactdocs.identity.models import (
    AccountId,
    Contrast,
    Font,
    Language,
    Motion,
    Preferences,
    TextSpacing,
    Theme,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqlitePreferencesRepository:
    """Implements ``ports.driven.PreferencesRepository`` (SQLite, libSQL and PostgreSQL).

    One JSON object per account, so a preference added later needs no migration: a key a row
    lacks, or a value the interface no longer offers, reads as that preference's default.
    """

    engine: AsyncEngine
    """The database engine."""

    async def get(self, account_id: AccountId) -> Preferences | None:
        """Return the preferences an account saved, or ``None`` when it never saved any.

        Args:
            account_id: The account.

        Returns:
            Its preferences, or ``None``.
        """
        query = select(account_preferences.c.preferences).where(
            account_preferences.c.account_id == account_id
        )
        async with self.engine.connect() as connection:
            stored = (await connection.execute(query)).scalar_one_or_none()
        return None if stored is None else _preferences(json.loads(stored))

    async def put(self, account_id: AccountId, preferences: Preferences) -> None:
        """Save an account's preferences, replacing the ones it had (one atomic upsert).

        Args:
            account_id: The account, which exists.
            preferences: Its new preferences.
        """
        values = {"preferences": json.dumps(_preference_values(preferences), sort_keys=True)}
        async with self.engine.begin() as connection:
            await connection.execute(
                _conflict_insert(connection, account_preferences)
                .values(account_id=account_id, **values)
                .on_conflict_do_update(
                    index_elements=[account_preferences.c.account_id], set_=values
                )
            )

    async def opted_in(self, account_ids: Collection[AccountId]) -> frozenset[AccountId]:
        """Return the accounts among these that agreed to be on the people leaderboard.

        Asked ``ACCOUNTS_PER_QUERY`` IDs at a time; a row whose ``leaderboard_opt_in`` is missing
        or not ``true`` has not agreed.

        Args:
            account_ids: The accounts to ask about.

        Returns:
            Those that opted in.
        """
        wanted = sorted(set(account_ids))
        found: set[AccountId] = set()
        async with self.engine.connect() as connection:
            for start in range(0, len(wanted), ACCOUNTS_PER_QUERY):
                batch = wanted[start : start + ACCOUNTS_PER_QUERY]
                query = select(account_preferences).where(
                    account_preferences.c.account_id.in_(batch)
                )
                for row in await connection.execute(query):
                    if _preferences(json.loads(row.preferences)).leaderboard_opt_in:
                        found.add(AccountId(row.account_id))
        return frozenset(found)


def _conflict_insert(
    bind: AsyncConnection | AsyncEngine, table: Table
) -> sqlite.Insert | postgresql.Insert:
    """Return an ``INSERT`` that takes ``ON CONFLICT`` clauses, in the database's dialect.

    Args:
        bind: Where the statement runs (SQLite, libSQL or PostgreSQL).
        table: The table to insert into.

    Returns:
        The statement; both dialects spell ``on_conflict_do_update``/``_nothing`` alike.
    """
    if bind.dialect.name == "postgresql":
        return postgres_insert(table)
    return sqlite_insert(table)


def _preference_values(preferences: Preferences) -> dict[str, Any]:
    """Return the JSON object a row stores.

    Args:
        preferences: The preferences.

    Returns:
        One plain value per preference.
    """
    return {
        "theme": preferences.theme.value,
        "contrast": preferences.contrast.value,
        "text_scale": preferences.text_scale,
        "text_spacing": preferences.text_spacing.value,
        "motion": preferences.motion.value,
        "font": preferences.font.value,
        "underline_links": preferences.underline_links,
        "large_targets": preferences.large_targets,
        "language": preferences.language.value,
        "library_logos": preferences.library_logos,
        "leaderboard_opt_in": preferences.leaderboard_opt_in,
        "code_colours": preferences.code_colours,
    }


def _preferences(stored: object) -> Preferences:
    """Read a row's JSON object back, a missing or no longer offered value as its default.

    Args:
        stored: The decoded JSON.

    Returns:
        The preferences.
    """
    values: Mapping[str, Any] = stored if isinstance(stored, dict) else {}
    defaults = Preferences()
    scale = values.get("text_scale")
    offered = type(scale) is int and scale in TEXT_SCALES
    return Preferences(
        theme=_choice(Theme, values.get("theme"), defaults.theme),
        contrast=_choice(Contrast, values.get("contrast"), defaults.contrast),
        text_scale=scale if offered else defaults.text_scale,
        text_spacing=_choice(TextSpacing, values.get("text_spacing"), defaults.text_spacing),
        motion=_choice(Motion, values.get("motion"), defaults.motion),
        font=_choice(Font, values.get("font"), defaults.font),
        underline_links=_flag(values.get("underline_links"), default=defaults.underline_links),
        large_targets=_flag(values.get("large_targets"), default=defaults.large_targets),
        language=_choice(Language, values.get("language"), defaults.language),
        library_logos=_flag(values.get("library_logos"), default=defaults.library_logos),
        leaderboard_opt_in=_flag(
            values.get("leaderboard_opt_in"), default=defaults.leaderboard_opt_in
        ),
        code_colours=_flag(values.get("code_colours"), default=defaults.code_colours),
    )


def _flag(value: object, *, default: bool) -> bool:
    """Return the stored yes or no, or the default when it is missing or not a boolean.

    Args:
        value: The stored value.
        default: The preference's default.

    Returns:
        The flag.
    """
    return value if isinstance(value, bool) else default


def _choice[E: StrEnum](kind: type[E], value: object, default: E) -> E:
    """Return the stored choice, or the default when it is missing or no longer offered.

    Args:
        kind: The enumeration of the choices.
        value: The stored value.
        default: The preference's default.

    Returns:
        The choice.
    """
    return next((choice for choice in kind if choice.value == value), default)
