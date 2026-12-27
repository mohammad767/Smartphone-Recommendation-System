"""Keep transport outages distinct from a product that was actually checked."""

from requests import RequestException


class AccessLimited(ValueError):
    """Stop the batch without automatic retries for a blocked source."""


def check_response(status):
    if status in (403, 429):
        raise AccessLimited(f"HTTP {status}")
    if status == 408 or 500 <= status < 600:
        raise RequestException(f"HTTP {status}")
    if status != 200:
        raise ValueError(f"HTTP {status}")
