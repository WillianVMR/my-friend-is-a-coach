"""Which address a request really came from (spec 5.6).

In production the application sits behind the host's reverse proxies, so the
TCP peer is a proxy, not the caller. Each proxy appends the address it received
the request from to X-Forwarded-For. Entries further left were supplied by the
caller and can be anything, so only the right-hand end of the list is trusted:
with N proxies, the caller is the Nth entry from the right.
"""

import ipaddress

from starlette.requests import HTTPConnection

UNKNOWN = "unknown"


def client_address(request: HTTPConnection, trusted_proxy_hops: int) -> str:
    """Return the caller's address, for rate limiting and the security log.

    `trusted_proxy_hops` is the number of reverse proxies in front of the
    application. With 0 the forwarded header is never read. When the header is
    missing, too short or not an address, the TCP peer is returned: that groups
    such requests together, which limits too much rather than too little.
    """
    peer = request.client.host if request.client else UNKNOWN
    if trusted_proxy_hops <= 0:
        return peer

    forwarded = [
        entry.strip()
        for value in request.headers.getlist("x-forwarded-for")
        for entry in value.split(",")
    ]
    if len(forwarded) < trusted_proxy_hops:
        return peer

    try:
        return str(ipaddress.ip_address(forwarded[-trusted_proxy_hops]))
    except ValueError:
        return peer
