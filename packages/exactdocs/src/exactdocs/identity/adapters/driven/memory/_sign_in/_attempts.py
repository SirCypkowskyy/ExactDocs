"""External sign-ins started and not finished yet."""

from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.identity.models import SignInAttempt


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemorySignInAttemptRepository:
    """Implements ``ports.driven.SignInAttemptRepository``. For tests."""

    attempts: dict[str, SignInAttempt] = field(default_factory=dict)
    """The attempts, by binding hash."""

    async def add(self, attempt: SignInAttempt, *, expired_before: datetime) -> None:
        """Store a new attempt after pruning the expired ones.

        Args:
            attempt: The attempt.
            expired_before: Attempts started before this are dropped.
        """
        for key in [k for k, a in self.attempts.items() if a.created_at < expired_before]:
            del self.attempts[key]
        self.attempts[attempt.binding_hash] = attempt

    async def take(self, binding_hash: str) -> SignInAttempt | None:
        """Remove and return the attempt of this binding.

        Args:
            binding_hash: The hash of the browser's binding value.

        Returns:
            The attempt, or ``None``.
        """
        return self.attempts.pop(binding_hash, None)
