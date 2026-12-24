"""Import the issuer's signing keys and check a token's signature with them."""

import logging
from collections.abc import Mapping
from typing import Any

from joserfc import jws, jwt
from joserfc.errors import BadSignatureError, InvalidKeyIdError, JoseError
from joserfc.jwk import KeySet

from exactdocs.identity.constants import SIGNING_KEY_TYPES
from exactdocs.identity.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)


def verify(token: str, keys: KeySet, algorithms: list[str]) -> jwt.Token:
    """Check the token's signature with the key it names, or with each key that fits.

    joserfc picks the key by ``kid``, and with several keys refuses a token without one. Such a
    token is tried against every key of the type its (accepted) algorithm signs with, whose own
    ``alg``, if it has one, is that algorithm; the first that verifies it wins.

    Args:
        token: The compact JWT.
        keys: The issuer's keys.
        algorithms: The algorithms accepted.

    Returns:
        The decoded token, its claims not checked yet.

    Raises:
        InvalidKeyIdError: The token names an unknown key, or names none and no key verifies it.

    joserfc's own errors (a malformed token, a wrong signature) pass through to the caller.
    """
    header = jws.extract_compact(token.encode()).protected
    alg = header.get("alg")
    if "kid" in header or len(keys.keys) <= 1 or alg not in algorithms:
        return jwt.decode(token, keys, algorithms=algorithms)
    kty = SIGNING_KEY_TYPES.get(str(alg)[:2])
    for key in keys.keys:
        if key.key_type != kty or key.get("alg", alg) != alg:
            continue
        try:
            return jwt.decode(token, key, algorithms=[str(alg)])
        except BadSignatureError:
            continue
    raise InvalidKeyIdError


def signing_keys(body: Mapping[str, Any], issuer: str) -> KeySet:
    """Import the JWKS's signature keys (never encryption keys, never a shared secret).

    Args:
        body: The JWKS document.
        issuer: The issuer, for the log.

    Returns:
        The keys.

    Raises:
        ProviderUnavailableError: The JWKS holds no usable signature key.
    """
    keys = body.get("keys")
    usable = [
        key
        for key in (keys if isinstance(keys, list) else [])
        if isinstance(key, dict) and key.get("use", "sig") == "sig" and key.get("kty") != "oct"
    ]
    try:
        return KeySet.import_key_set({"keys": usable})
    except (JoseError, ValueError, TypeError) as error:
        logger.warning("OIDC %s: the JWKS cannot be read (%s)", issuer, type(error).__name__)
        raise ProviderUnavailableError from None
