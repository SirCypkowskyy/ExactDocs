"""Scriptable identity provider for role-rule tests."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from exactdocs.identity.models import ExternalClaims, ExternalGrant

ISSUER = "https://idp.example.com"


@dataclass(slots=True)
class Clock:
    at: datetime = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.at


class Hasher:
    async def hash(self, password: str) -> str:
        return password

    async def verify(self, password_hash: str, password: str) -> bool:
        return password_hash == password


class Box:
    def seal(self, plaintext: str) -> str:
        return plaintext

    def open(self, sealed: str) -> str:
        return sealed


@dataclass(slots=True)
class Provider:
    """Trusts any code; answers with whoever the test scripted, now."""

    people: dict[str, ExternalClaims] = field(default_factory=dict)
    next_subject: str = ""

    def add(self, subject: str, *, groups: frozenset[str] = frozenset(), roles=frozenset()):
        self.people[subject] = ExternalClaims(
            issuer=ISSUER, subject=subject, username=subject, groups=groups, roles=roles
        )
        self.next_subject = subject

    async def authorization_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        del nonce, code_verifier
        return f"{ISSUER}/authorize?state={state}"

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalGrant:
        del code, code_verifier, nonce
        return ExternalGrant(claims=self.people[self.next_subject], refresh_token="refresh")

    async def verify_id_token(self, id_token: str) -> ExternalClaims:
        return self.people[id_token]

    async def refresh(self, refresh_token: str, *, subject: str) -> ExternalGrant:
        return ExternalGrant(claims=self.people[subject], refresh_token=refresh_token)
