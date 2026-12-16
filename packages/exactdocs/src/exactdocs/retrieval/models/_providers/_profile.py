"""A provider profile: one named model endpoint, its fields checked against its kind."""

from dataclasses import dataclass, field
from typing import NoReturn
from urllib.parse import urlsplit, urlunsplit

from exactdocs.retrieval.constants import (
    _KIND_FIELDS,
    _OPTIONAL_KIND_FIELDS,
    CREDENTIAL_HEADER_SUFFIXES,
    CREDENTIAL_HEADERS,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_RETRIES,
    DNS_LABEL,
    HEADER_NAME,
    MASK,
    MAX_HEADER_VALUE,
    MAX_HEADERS,
    MAX_REQUEST_TIMEOUT,
    MAX_RETRIES,
    PROFILE_NAME,
)
from exactdocs.retrieval.errors import InvalidProviderError
from exactdocs.retrieval.models._providers._kinds import (
    AnthropicPlatform,
    AzureAuth,
    KeySource,
    ProfileOrigin,
    ProviderKind,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderProfile:
    """One named model endpoint, configured once and used by any role (``<name>:<model>``).

    It never holds a plaintext key: a stored key is sealed, a file is named, an environment key
    stays in bootstrap. Header values and the proxy are left out of the repr.
    """

    name: str
    """Lower case, digits, ``_`` and ``-``."""
    kind: ProviderKind
    """What it talks to."""
    origin: ProfileOrigin = ProfileOrigin.API
    """Configuration (read-only here) or the REST API."""
    base_url: str | None = None
    """The endpoint; required for gateways, servers and Azure, the platform's own otherwise."""
    key: KeySource = KeySource.NONE
    """Where the key comes from."""
    sealed_key: str | None = field(default=None, repr=False)
    """The key sealed by the secret box (``KeySource.SEALED``)."""
    key_file: str | None = None
    """The file holding the key (``KeySource.FILE``)."""
    headers: tuple[tuple[str, str], ...] = field(default=(), repr=False)
    """Extra headers of every call; their values never appear in logs or the REST API."""
    proxy: str | None = field(default=None, repr=False)
    """An HTTP(S) proxy for this profile's calls only."""
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT
    """Overall timeout of one call, in seconds."""
    max_retries: int = DEFAULT_RETRIES
    """Retries of one call (the SDK's: the one retry layer)."""
    api_version: str | None = None
    """Azure OpenAI's API version."""
    project: str | None = None
    """The Google Cloud project (Vertex AI, Claude on Vertex)."""
    location: str | None = None
    """The Google Cloud location, or the AWS region for Claude on Bedrock."""
    credentials_file: str | None = None
    """A Google service-account file."""
    adc: bool = False
    """Google Application Default Credentials (``credentials = "adc"``), only when said so."""
    platform: AnthropicPlatform | None = None
    """Where an ``anthropic`` profile reaches Claude; ``api`` when unset."""
    auth: AzureAuth | None = None
    """How an Azure profile signs its calls; ``key`` when unset."""
    resource: str | None = None
    """The Azure resource name (Azure OpenAI, Claude on Foundry), instead of ``base_url``."""

    def __post_init__(self) -> None:
        """Check the fields against the kind.

        Raises:
            InvalidProviderError: A field is missing, malformed, or does not apply to the kind.
        """
        if not PROFILE_NAME.fullmatch(self.name):
            raise InvalidProviderError(
                self.name, "the name may hold only a-z, 0-9, '_' and '-' (64 at most)"
            )
        self._check_common()
        self._check_kind_fields()
        self._check_ambient_identity()  # first: its reason is the one that matters
        match self.kind:
            case ProviderKind.AZURE:
                self._check_azure()
            case ProviderKind.GOOGLE_VERTEX:
                self._check_google_credentials(express=True)
            case ProviderKind.ANTHROPIC:
                self._check_anthropic()
            case ProviderKind.LOCAL:
                if self.base_url or self.key is not KeySource.NONE or self.headers or self.proxy:
                    self._fail("a local profile has no endpoint, key, headers or proxy")
            case _:
                pass
        if self.kind.needs_base_url and not self.base_url and not self._derived_endpoint:
            self._fail(f"kind {self.kind.value} needs base_url")
        if self.kind.needs_key and self.key is KeySource.NONE:
            self._fail(f"kind {self.kind.value} needs a key")

    def _fail(self, reason: str) -> NoReturn:
        """Raise the profile's validation error.

        Args:
            reason: A fixed text.

        Raises:
            InvalidProviderError: Always.
        """
        raise InvalidProviderError(self.name, reason)

    def _check_common(self) -> None:
        """Check the fields every kind has: key, URLs, limits and headers."""
        if (self.key is KeySource.SEALED) != (self.sealed_key is not None):
            self._fail("a sealed key needs its sealed text, and only then")
        if (self.key is KeySource.FILE) != bool(self.key_file):
            self._fail("api_key_file needs a path, and only then")
        if self.base_url is not None and not _is_url(self.base_url, {"http", "https"}):
            self._fail("base_url must be an http:// or https:// URL")
        if self.proxy is not None and not _is_url(self.proxy, {"http", "https", "socks5"}):
            self._fail("proxy must be an http://, https:// or socks5:// URL")
        if not 0 < self.request_timeout <= MAX_REQUEST_TIMEOUT:
            self._fail(f"request_timeout must be above 0 and at most {MAX_REQUEST_TIMEOUT:g}")
        if not 0 <= self.max_retries <= MAX_RETRIES:
            self._fail(f"max_retries must be between 0 and {MAX_RETRIES}")
        for field_name in ("resource", "location", "project"):
            value = getattr(self, field_name)
            if value is not None and not DNS_LABEL.fullmatch(value):
                self._fail(
                    f"{field_name} must be a single name of letters, digits and inner hyphens "
                    "(63 at most): it becomes part of the endpoint's host or path"
                )
        self._check_headers()

    def _check_headers(self) -> None:
        """At most ``MAX_HEADERS`` extra headers, token names, one-line values, no credentials.

        A header that carries a credential would sit unsealed in the database and the file:
        the key belongs in the key field, which is sealed (or read from a file).
        """
        if len(self.headers) > MAX_HEADERS:
            self._fail(f"at most {MAX_HEADERS} headers")
        for header, value in self.headers:
            if not HEADER_NAME.fullmatch(header):
                self._fail("a header name must be an HTTP token")
            lowered = header.lower()
            if lowered in CREDENTIAL_HEADERS or lowered.endswith(CREDENTIAL_HEADER_SUFFIXES):
                self._fail(
                    f"header {header} carries a credential: use the key field (api_key, "
                    "api_key_file), which is sealed"
                )
            if len(value) > MAX_HEADER_VALUE or any(c in value for c in "\r\n\0"):
                self._fail(f"the value of header {header} is too long or holds a line break")

    def _check_kind_fields(self) -> None:
        """Refuse fields that do not apply to the kind (and the Anthropic platform)."""
        if self.platform is not None and self.kind is not ProviderKind.ANTHROPIC:
            self._fail("platform applies to kind anthropic only")
        if self.kind is ProviderKind.ANTHROPIC:
            scope = f"anthropic/{self.anthropic_platform.value}"
            where = f"platform {self.anthropic_platform.value}"
        else:
            scope = where = self.kind.value
        allowed = _KIND_FIELDS.get(scope, frozenset())
        for name in _OPTIONAL_KIND_FIELDS:
            if name not in allowed and getattr(self, name) not in {None, False}:
                self._fail(f"{name} does not apply to {where}")

    def _check_azure(self) -> None:
        """Azure OpenAI: ``base_url`` or ``resource`` (one), an API version, a key or Entra ID."""
        if not self.api_version:
            self._fail("Azure OpenAI needs api_version")
        if self.base_url and self.resource:
            self._fail("Azure OpenAI needs base_url or resource, not both")
        self._check_azure_auth()

    def _check_ambient_identity(self) -> None:
        """The server's own cloud identity only from configuration, only to official endpoints.

        ADC, a service-account file and Entra ID are the identity of the machine ExactDocs runs
        on, not a secret the profile holds. A profile using one is configured by the operator
        (the environment or the TOML file), never over the REST API, and takes no ``base_url``:
        its endpoint is derived from ``location`` or ``resource`` and is always Google's or
        Azure's, so the token never reaches another host.
        """
        if not self.uses_ambient_identity:
            return
        if self.origin is ProfileOrigin.API:
            self._fail(
                'credentials = "adc", credentials_file, auth = "entra" and Claude on Bedrock '
                "use the server's own cloud identity: configure them in the environment or the "
                "configuration file"
            )
        if self.base_url:
            self._fail(
                "a profile using the server's cloud identity takes no base_url: its endpoint is "
                "derived from location or resource"
            )

    @property
    def uses_ambient_identity(self) -> bool:
        """Say whether calls are signed with the server's own cloud identity.

        Returns:
            True with ``credentials = "adc"``, a ``credentials_file``, ``auth = "entra"``, or
            Claude on Bedrock (signed with the server's AWS identity: boto3's default chain or
            ``AWS_BEARER_TOKEN_BEDROCK``).
        """
        bedrock = (
            self.kind is ProviderKind.ANTHROPIC
            and self.anthropic_platform is AnthropicPlatform.BEDROCK
        )
        return self.adc or bool(self.credentials_file) or self.auth is AzureAuth.ENTRA or bedrock

    @property
    def _derived_endpoint(self) -> bool:
        """Say whether the endpoint comes from ``resource`` instead of ``base_url``.

        Returns:
            True for Azure OpenAI with a ``resource``.
        """
        return self.kind is ProviderKind.AZURE and bool(self.resource)

    def _check_azure_auth(self) -> None:
        """A key with ``auth = "key"`` (the default), none with ``auth = "entra"``."""
        if self.auth is AzureAuth.ENTRA and self.key is not KeySource.NONE:
            self._fail('auth = "entra" takes no key')
        if self.auth is not AzureAuth.ENTRA and self.key is KeySource.NONE:
            self._fail('needs a key, or auth = "entra"')

    def _check_google_credentials(self, *, express: bool) -> None:
        """Vertex AI: a service-account file, ``adc``, or (Vertex Express mode) a key; one only.

        Args:
            express: Whether a key alone (Express mode) is allowed.
        """
        ways = [bool(self.credentials_file), self.adc, self.key is not KeySource.NONE]
        if sum(ways) != 1 or (self.key is not KeySource.NONE and not express):
            what = 'credentials_file, credentials = "adc"' + (" or a key" if express else "")
            self._fail(f"needs exactly one of {what}")
        if self.key is KeySource.NONE and not (self.project and self.location):
            self._fail("needs project and location")

    def _check_anthropic(self) -> None:
        """Claude: what each platform needs."""
        match self.anthropic_platform:
            case AnthropicPlatform.API:
                if self.key is KeySource.NONE and not self.base_url:
                    self._fail("the Anthropic API needs a key (only a gateway at base_url may not)")
            case AnthropicPlatform.VERTEX:
                if self.base_url:
                    self._fail("Claude on Vertex AI takes project and location, not base_url")
                self._check_google_credentials(express=False)
            case AnthropicPlatform.FOUNDRY:
                if bool(self.base_url) == bool(self.resource):
                    self._fail("Claude on Azure AI Foundry needs base_url or resource, not both")
                self._check_azure_auth()
            case AnthropicPlatform.BEDROCK:
                if not self.location or self.key is not KeySource.NONE:
                    self._fail("Claude on Bedrock needs location (the AWS region) and no key")

    @property
    def anthropic_platform(self) -> AnthropicPlatform:
        """Where an ``anthropic`` profile reaches Claude.

        Returns:
            ``platform``, or ``api`` when unset.
        """
        return self.platform or AnthropicPlatform.API

    def same_endpoint(self, other: ProviderProfile) -> bool:
        """Tell whether two profiles send their calls (and so their key) to the same place.

        Args:
            other: The other profile.

        Returns:
            True when kind, platform, endpoint, project, location and proxy are all equal.
        """
        fields = ("kind", "platform", "base_url", "resource", "project", "location", "proxy")
        return all(getattr(self, f) == getattr(other, f) for f in fields)

    @property
    def read_only(self) -> bool:
        """Say whether the REST API may not change it.

        Returns:
            True for a profile of the environment or the configuration file.
        """
        return self.origin is ProfileOrigin.CONFIGURATION

    @property
    def header_names(self) -> tuple[str, ...]:
        """Name the extra headers, never their values.

        Returns:
            The header names, in order.
        """
        return tuple(header for header, _ in self.headers)

    @property
    def shown_proxy(self) -> str | None:
        """Show the proxy without its password.

        Returns:
            The proxy URL with any password masked, or ``None``.
        """
        if self.proxy is None:
            return None
        parts = urlsplit(self.proxy)
        if parts.password is None:
            return self.proxy
        host = parts.netloc.rpartition("@")[2]
        return urlunsplit(parts._replace(netloc=f"{parts.username}:{MASK}@{host}"))


def _is_url(text: str, schemes: set[str]) -> bool:
    """Tell whether ``text`` is an absolute URL with a host in one of ``schemes``.

    Args:
        text: The URL.
        schemes: The schemes allowed.

    Returns:
        True when it is.
    """
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in schemes and bool(parts.hostname) and not any(c.isspace() for c in text)
