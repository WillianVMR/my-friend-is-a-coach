"""Which address a request is counted under by the login rate limit."""

import pytest
from starlette.requests import Request

from app.auth.client import client_address

PEER = "10.0.0.9"  # whoever opened the TCP connection: the last proxy, in production
CLIENT = "203.0.113.7"


def make_request(*forwarded_for: str, peer: str | None = PEER) -> Request:
    return Request(
        {
            "type": "http",
            "client": (peer, 51234) if peer else None,
            "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded_for],
        }
    )


def test_with_no_trusted_proxy_the_peer_is_used_and_the_header_ignored() -> None:
    request = make_request("6.6.6.6")

    assert client_address(request, trusted_proxy_hops=0) == PEER


def test_one_proxy_the_last_forwarded_address_is_the_client() -> None:
    assert client_address(make_request(CLIENT), trusted_proxy_hops=1) == CLIENT


def test_addresses_the_client_put_in_the_header_itself_are_ignored() -> None:
    # A proxy appends to whatever the client sent, so only the right-hand end
    # of the list can be trusted.
    request = make_request(f"6.6.6.6, 7.7.7.7, {CLIENT}")

    assert client_address(request, trusted_proxy_hops=1) == CLIENT


def test_two_proxies_the_client_is_second_from_the_right() -> None:
    request = make_request(f"6.6.6.6, {CLIENT}, 172.16.0.1")

    assert client_address(request, trusted_proxy_hops=2) == CLIENT


def test_the_chain_render_sends_resolves_to_the_caller() -> None:
    # The shape read from the live service's log on 2026-11-30, with documentation
    # addresses: a value the caller made up, then the caller (added by Cloudflare),
    # Cloudflare's edge (added by Render's edge) and Render's edge (added by its
    # internal proxy). The connection itself comes from a proxy on the same machine.
    # render.yaml sets TRUSTED_PROXY_HOPS to 3 because of this.
    request = make_request(f"192.0.2.77,{CLIENT}, 198.51.100.20, 10.0.0.3", peer="127.0.0.1")

    assert client_address(request, trusted_proxy_hops=3) == CLIENT


def test_header_repeated_on_several_lines_is_read_as_one_list() -> None:
    request = make_request("6.6.6.6", f"{CLIENT}, 172.16.0.1")

    assert client_address(request, trusted_proxy_hops=2) == CLIENT


def test_spaces_around_addresses_are_ignored() -> None:
    assert client_address(make_request(f"  {CLIENT}  "), trusted_proxy_hops=1) == CLIENT


def test_ipv6_addresses_are_normalized() -> None:
    request = make_request("2001:0DB8:0000:0000:0000:0000:0000:0001")

    assert client_address(request, trusted_proxy_hops=1) == "2001:db8::1"


@pytest.mark.parametrize(
    ("forwarded_for", "hops"),
    [
        ((), 1),  # no header at all
        ((CLIENT,), 2),  # shorter than the proxy chain: did not come through it
        (("",), 1),
        (("not-an-address",), 1),
        ((f"{CLIENT}:443",), 1),
        (("203.0.113.7\r\nX-Injected: 1",), 1),
    ],
)
def test_anything_unexpected_falls_back_to_the_peer(
    forwarded_for: tuple[str, ...], hops: int
) -> None:
    # Falling back groups such requests under one key, which errs towards
    # limiting too much rather than too little.
    assert client_address(make_request(*forwarded_for), trusted_proxy_hops=hops) == PEER


def test_no_peer_and_no_usable_header_is_unknown() -> None:
    assert client_address(make_request(peer=None), trusted_proxy_hops=0) == "unknown"
