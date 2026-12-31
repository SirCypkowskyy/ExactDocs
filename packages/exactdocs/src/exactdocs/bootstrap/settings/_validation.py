"""Where the settings come from and the checks on single fields, the third part of Settings."""

import os
from pathlib import Path

from croniter import croniter
from pydantic import SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, InitSettingsSource, PydanticBaseSettingsSource

from exactdocs.bootstrap.constants import SETTINGS_FILE_VARIABLE
from exactdocs.bootstrap.indexes.constants import DATABASE_BACKEND, INDEX_BACKENDS
from exactdocs.bootstrap.settings._files import read_config_file
from exactdocs.bootstrap.settings._services import ServiceSettings


class CheckedSettings(ServiceSettings):
    """Where the settings are read from, and the checks on single fields."""

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Read the arguments, the environment, ``.env``, then the ``EXACTDOCS_CONFIG_FILE`` TOML.

        Earlier sources win, field by field: the environment over the file.

        Args:
            settings_cls: The settings class.
            init_settings: Arguments given to ``Settings(...)``.
            env_settings: ``EXACTDOCS_*`` variables.
            dotenv_settings: A ``.env`` file.
            file_secret_settings: The secrets directory.

        Returns:
            The sources, highest priority first.
        """
        sources = [init_settings, env_settings, dotenv_settings]
        if path := os.environ.get(SETTINGS_FILE_VARIABLE, "").strip():
            sources.append(
                InitSettingsSource(settings_cls, init_kwargs=read_config_file(Path(path)))
            )
        return (*sources, file_secret_settings)

    @field_validator("auto_sync_schedule")
    @classmethod
    def _schedule_is_a_cron_expression(cls, value: str) -> str:
        """Refuse an ``auto_sync_schedule`` that is not a cron expression.

        Args:
            value: The raw setting.

        Returns:
            The expression, unchanged.

        Raises:
            ValueError: It is not a cron expression of 5 or 6 fields.
        """
        if not croniter.is_valid(value, second_at_beginning=True):
            message = (
                "EXACTDOCS_AUTO_SYNC_SCHEDULE must be a cron expression with 5 fields, or 6 with "
                "the seconds first (e.g. '0 * * * * *', every minute)"
            )
            raise ValueError(message)
        return value

    @field_validator("search_backend", "vector_backend", mode="before")
    @classmethod
    def _known_backend(cls, value: object, info: ValidationInfo) -> object:
        """Refuse a backend name that is not registered, or cannot hold that index.

        Args:
            value: The raw setting.
            info: Which setting it is.

        Returns:
            The name in lower case; ``database`` when blank.

        Raises:
            ValueError: No backend has this name, or it cannot hold this index.
        """
        if not isinstance(value, str):
            return value
        name = value.strip().lower() or DATABASE_BACKEND
        role = "search" if info.field_name == "search_backend" else "vectors"
        variable = f"EXACTDOCS_{(info.field_name or '').upper()}"
        if name == DATABASE_BACKEND:
            return name
        kind = INDEX_BACKENDS.get(name)
        if kind is None:
            known = ", ".join([DATABASE_BACKEND, *sorted(INDEX_BACKENDS)])
            message = f"{variable}={value!r} is not a known index backend (known: {known})"
            raise ValueError(message)
        if (kind.search if role == "search" else kind.vectors) is None:
            message = f"{variable}: the {name} backend cannot hold the {role} index"
            raise ValueError(message)
        return name

    @field_validator("index_backends", mode="before")
    @classmethod
    def _lower_case_backends(cls, value: object) -> object:
        """Name each backend's options table in lower case, as the backend settings are.

        Args:
            value: The raw tables.

        Returns:
            The tables, keyed in lower case.
        """
        if isinstance(value, dict):
            return {str(k).lower(): v for k, v in value.items()}
        return value

    @field_validator("github_app", mode="before")
    @classmethod
    def _blank_github_app_is_unset(cls, value: object) -> object:
        """Treat a GitHub App whose every value is blank as unset, as a Compose file passes it.

        Args:
            value: The raw section.

        Returns:
            ``None`` when nothing is set in it, the section otherwise.
        """
        if isinstance(value, dict) and not any(
            item.strip() if isinstance(item, str) else item for item in value.values()
        ):
            return None
        return value

    @field_validator("secret_key", "secret_key_previous", "models_dir", mode="before")
    @classmethod
    def _blank_secret_key_is_unset(cls, value: object) -> object:
        """Treat a blank secret key or models directory as unset.

        Args:
            value: The raw setting.

        Returns:
            ``None`` for blank text, the value otherwise.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("metrics_token", mode="before")
    @classmethod
    def _trimmed_metrics_token(cls, value: object) -> object:
        """Trim the token as Prometheus trims its ``credentials_file``; blank is unset.

        A token kept in a file usually ends in a newline: kept, every scrape would get a 401.

        Args:
            value: The raw setting.

        Returns:
            The token without surrounding whitespace, or ``None`` when nothing is left.
        """
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str):
            return value.strip() or None
        return value
