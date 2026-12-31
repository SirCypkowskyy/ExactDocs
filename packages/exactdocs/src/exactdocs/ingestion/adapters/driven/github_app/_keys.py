"""The private key the app proves itself with."""

from joserfc.errors import JoseError
from joserfc.jwk import RSAKey


def read_private_key(pem: str) -> RSAKey:
    r"""Read the RSA private key GitHub generated for the app.

    Args:
        pem: The PEM file's text; ``\n`` written out, as in a one-line variable, is a line break.

    Returns:
        The key.

    Raises:
        ValueError: It is not an RSA private key in PEM form without a passphrase. The message
            does not repeat the text.
    """
    message = "it is not an RSA private key in PEM form (the .pem file GitHub generates)"
    text = pem.replace("\\n", "\n").strip()
    if "PRIVATE KEY-----" not in text:
        raise ValueError(message)
    try:
        key = RSAKey.import_key(text)
    except JoseError, ValueError, TypeError:
        raise ValueError(message) from None
    if not key.is_private:
        raise ValueError(message)
    return key
