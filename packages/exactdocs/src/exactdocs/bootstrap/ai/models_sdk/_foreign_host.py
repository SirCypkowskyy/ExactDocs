"""The error of a call that tried to leave its profile's endpoint."""

import httpx2


class ForeignHostError(httpx2.TransportError):
    """A call of a profile tried to reach another host than the profile's endpoint."""
