"""Set or clear an account's own default mode."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import AccountRetrievalOut, SetAccountRetrievalCommand
from exactdocs.retrieval.use_cases._modes._administration._account._retrieval import (
    account_retrieval,
)
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class SetAccountRetrievalUseCase:
    """Implements ``ports.driving.SetAccountRetrieval``."""

    modes: RetrievalModes
    """The instance's modes and the mode policy."""

    async def __call__(self, command: SetAccountRetrievalCommand) -> AccountRetrievalOut:
        """Store the account's own default mode, or clear it.

        The mode must be one the account may use and that the instance's own roles can run
        now (``ModeRegistry.check`` refuses it otherwise). One that stops being either later is
        skipped at search time, with a fallback reason.

        Args:
            command: The account and its mode.

        Returns:
            Its own mode, the effective mode and each mode's state.
        """
        mode = None
        if command.mode is not None:
            mode = (await self.modes.for_caller(None)).check(command.mode)
        await self.modes.policy.settings.set_account_mode(command.account, mode)
        return await account_retrieval(self.modes, command.account)
