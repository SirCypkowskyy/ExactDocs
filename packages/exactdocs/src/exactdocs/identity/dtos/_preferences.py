"""What an account chooses: interface preferences and the people leaderboard."""

from typing import Literal, Self

from pydantic import (
    StrictBool,
)

from exactdocs.identity.dtos._base import Dto
from exactdocs.identity.models import (
    Contrast,
    Font,
    Language,
    Motion,
    Preferences,
    TextScale,
    TextSpacing,
    Theme,
)


class InterfacePreferences(Dto):
    """How a person wants the interface to look and behave.

    Every setting is required but `leaderboard_opt_in` (#510) and `code_colours` (#1192): a client
    written before one existed does not send it, and keeps the choice already saved.
    """

    theme: Literal["light", "dark", "system"]
    """Colour scheme: `light`, `dark`, or `system` to follow the operating system. Default
    `system`."""
    contrast: Literal["standard", "more"]
    """Contrast of text and controls: `standard` or `more`. Default `standard`."""
    text_scale: TextScale
    """Text size in percent of the default size: 90, 100, 110, 125 or 150. Default 100."""
    text_spacing: Literal["standard", "wide"]
    """Spacing of lines, words and letters: `standard`, or `wide` (WCAG 1.4.12's minimums).
    Default `standard`."""
    motion: Literal["system", "reduced", "full"]
    """Animations: `system` follows the operating system's reduced-motion setting; `reduced` and
    `full` override it. Default `system`."""
    font: Literal["default", "hyperlegible", "dyslexic", "system"]
    """Typeface: `default`, `hyperlegible` (a typeface for low vision), `dyslexic` (one for
    dyslexic readers) or `system` (the operating system's). Default `default`."""
    underline_links: StrictBool
    """Whether every link is underlined, not only told apart by its colour. Default `false`."""
    large_targets: StrictBool
    """Whether buttons and links get larger hit areas. Default `false`."""
    language: Literal["system", "en", "pl"]
    """Interface language: `en` (English), `pl` (Polish), or `system` to follow the browser's.
    Default `system`."""
    library_logos: StrictBool
    """Whether libraries show their logos, and generic icons where they have none; `false` hides
    both. Default `true`."""
    leaderboard_opt_in: StrictBool = False
    """Whether the person agrees to be shown by name on the people leaderboard while the operator
    has it on (`GET /stats/settings`). Without it they are on no people leaderboard, and nobody
    sees their usage except as part of totals. Default `false`. A save may leave this one
    setting out: a client that does not know it keeps the choice already saved (`false` if none)."""
    code_colours: StrictBool = True
    """Whether code, and the commands and configs to copy, have syntax colours; `false` shows them
    in the colour of the text. Default `true`. A save may leave it out: a client that does not know
    it keeps the choice already saved (`true` if none)."""

    @classmethod
    def from_model(cls, preferences: Preferences) -> Self:
        """Map the domain's preferences to their boundary representation.

        Args:
            preferences: The preferences.

        Returns:
            Their representation.
        """
        return cls(
            theme=preferences.theme.value,
            contrast=preferences.contrast.value,
            text_scale=preferences.text_scale,
            text_spacing=preferences.text_spacing.value,
            motion=preferences.motion.value,
            font=preferences.font.value,
            underline_links=preferences.underline_links,
            large_targets=preferences.large_targets,
            language=preferences.language.value,
            library_logos=preferences.library_logos,
            leaderboard_opt_in=preferences.leaderboard_opt_in,
            code_colours=preferences.code_colours,
        )

    def to_model(self) -> Preferences:
        """Convert to the domain value.

        Returns:
            The preferences.
        """
        return Preferences(
            theme=Theme(self.theme),
            contrast=Contrast(self.contrast),
            text_scale=self.text_scale,
            text_spacing=TextSpacing(self.text_spacing),
            motion=Motion(self.motion),
            font=Font(self.font),
            underline_links=self.underline_links,
            large_targets=self.large_targets,
            language=Language(self.language),
            library_logos=self.library_logos,
            leaderboard_opt_in=self.leaderboard_opt_in,
            code_colours=self.code_colours,
        )


class GetPreferencesQuery(Dto):
    """Read an account's interface preferences."""

    account_id: str
    """The account, as the caller is signed in."""


class SavePreferencesCommand(Dto):
    """Save an account's interface preferences, replacing the ones it had."""

    account_id: str
    """The account, as the caller is signed in."""
    preferences: InterfacePreferences
    """Its new preferences; a setting left out keeps the choice already saved."""


class AccountPreferences(Dto):
    """An account's interface preferences, and whether it saved them."""

    saved: bool
    """`false` while the account never saved any: `preferences` then holds the defaults, and a
    browser keeps (and may save) the ones it already applies."""
    preferences: InterfacePreferences
    """The saved preferences, or the defaults when `saved` is `false`."""

    @classmethod
    def from_model(cls, preferences: Preferences | None) -> Self:
        """Map what an account saved to its boundary representation.

        Args:
            preferences: The saved preferences, or ``None`` when the account never saved any.

        Returns:
            The preferences, or the defaults, and whether they were saved.
        """
        return cls(
            saved=preferences is not None,
            preferences=InterfacePreferences.from_model(preferences or Preferences()),
        )


class LeaderboardPeopleQuery(Dto):
    """Which of these accounts may be shown by name on the people leaderboard (#510)."""

    account_ids: list[str]
    """The accounts asked about (any number; unknown IDs are simply not among the answer)."""


class LeaderboardPerson(Dto):
    """An account that agreed to be shown by name on the people leaderboard."""

    id: str
    """The account ID."""
    username: str
    """Its username, as everyone sees it."""


class LeaderboardPeople(Dto):
    """The accounts among those asked about that may be shown by name."""

    people: list[LeaderboardPerson]
    """Existing, enabled accounts that opted in (`leaderboard_opt_in`), sorted by ID."""
