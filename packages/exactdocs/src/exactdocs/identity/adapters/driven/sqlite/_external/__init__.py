"""Identities at a provider, linked to accounts, with the groups and roles they bring."""

from exactdocs.identity.adapters.driven.sqlite._external._identities import (
    SqliteExternalIdentityRepository,
)

__all__ = ["SqliteExternalIdentityRepository"]
