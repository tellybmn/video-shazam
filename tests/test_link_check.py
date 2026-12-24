"""Tests for link_check.py; test_link_safety.py holds the contract and this file covers the rest."""

import socket
from dataclasses import FrozenInstanceError

import pytest

from video_shazam.link_check import CheckedLink, UnsafeLinkError, check_link, resolve_host

PUBLIC_IP = "142.250.80.46"


def resolves_to(*addresses: str):
    """Make a fake DNS lookup that returns the given addresses."""

    def resolve(host: str) -> list[str]:
        return list(addresses)

    return resolve


@pytest.mark.parametrize(
    "url",
    [
        "https://[bad/",
        "https://[::1",
    ],
)
def test_refuses_malformed_urls(url: str) -> None:
    with pytest.raises(UnsafeLinkError):
        check_link(url, resolves_to(PUBLIC_IP))


def test_refuses_invalid_port() -> None:
    with pytest.raises(UnsafeLinkError):
        check_link("https://www.tiktok.com:99999/", resolves_to(PUBLIC_IP))


def test_refuses_lookalike_letter_that_lowercases_to_a_plain_one() -> None:
    # U+212A is the Kelvin sign. Python's lower() turns it into a normal "k".
    with pytest.raises(UnsafeLinkError):
        check_link("https://www.ti\u212atok.com/@someone/video/1", resolves_to(PUBLIC_IP))


def test_accepts_explicit_443_port() -> None:
    checked = check_link("https://www.tiktok.com:443/@someone/video/1", resolves_to(PUBLIC_IP))
    assert checked.host == "www.tiktok.com"
    assert checked.addresses == [PUBLIC_IP]


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com/a\\b",
        "https://www.tiktok.com/a b",
        "https://www.tiktok.com/a\nb",
        "https://www.tiktok.com/a\tb",
        "https://www.tiktok.com/a\x7fb",
    ],
)
def test_refuses_backslash_whitespace_and_del(url: str) -> None:
    with pytest.raises(UnsafeLinkError):
        check_link(url, resolves_to(PUBLIC_IP))


@pytest.mark.parametrize(
    "address",
    [
        "2002:7f00:1::",
        "2002:a00:1::1",
        "fec0::1",
        "64:ff9b::7f00:1",
        "2001:db8::1",
        "198.18.0.1",
        "240.0.0.1",
        "ff0e::1",
        "not-an-ip",
    ],
)
def test_refuses_non_public_addresses(address: str) -> None:
    with pytest.raises(UnsafeLinkError):
        check_link("https://www.tiktok.com/@someone/video/1", resolves_to(address))


def test_accepts_public_ipv6_address() -> None:
    ipv6 = "2607:f8b0:4004:800::200e"
    checked = check_link("https://www.tiktok.com/@someone/video/1", resolves_to(ipv6))
    assert checked.addresses == [ipv6]


def test_resolve_receives_lowercase_host_and_is_not_called_on_refusal() -> None:
    seen_hosts: list[str] = []

    def tracking_resolve(host: str) -> list[str]:
        seen_hosts.append(host)
        return [PUBLIC_IP]

    check_link("https://WWW.TikTok.COM/@a/video/1", tracking_resolve)
    assert seen_hosts == ["www.tiktok.com"]

    with pytest.raises(UnsafeLinkError):
        check_link("https://evil.example/video/1", tracking_resolve)
    assert seen_hosts == ["www.tiktok.com"]


def test_error_messages_do_not_leak_link_host_or_address() -> None:
    off_allowlist_host = "distinctive-evil-host.example"
    off_allowlist_path = "/secret-clip-path-9876"
    off_allowlist_url = f"https://{off_allowlist_host}{off_allowlist_path}"

    with pytest.raises(UnsafeLinkError) as off_exc:
        check_link(off_allowlist_url, resolves_to(PUBLIC_IP))
    msg = str(off_exc.value)
    assert off_allowlist_url not in msg
    assert off_allowlist_host not in msg
    assert off_allowlist_path not in msg

    private_ip = "10.0.0.5"
    allowed_host = "www.tiktok.com"
    allowed_url = f"https://{allowed_host}/@someone/video/9876"
    with pytest.raises(UnsafeLinkError) as priv_exc:
        check_link(allowed_url, resolves_to(private_ip))
    priv_msg = str(priv_exc.value)
    assert allowed_url not in priv_msg
    assert allowed_host not in priv_msg
    assert private_ip not in priv_msg

    with pytest.raises(UnsafeLinkError) as malformed_exc:
        check_link("https://[bad/", resolves_to(PUBLIC_IP))
    assert malformed_exc.value.__suppress_context__ is True


def test_checked_link_is_frozen() -> None:
    checked = CheckedLink(
        url="https://www.tiktok.com/", host="www.tiktok.com", addresses=[PUBLIC_IP]
    )
    with pytest.raises(FrozenInstanceError):
        checked.host = "other.example"  # type: ignore[misc]


def test_resolve_host_deduplicates_preserving_order(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_infos = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.80.46", 443)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2607:f8b0:4004:800::200e", 443, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.80.46", 443)),
    ]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: fake_infos)
    assert resolve_host("www.tiktok.com") == ["142.250.80.46", "2607:f8b0:4004:800::200e"]


def test_resolve_host_turns_oserror_into_unsafe_link_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_getaddrinfo(*args: object, **kwargs: object) -> list[object]:
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", failing_getaddrinfo)
    with pytest.raises(UnsafeLinkError):
        resolve_host("www.tiktok.com")


@pytest.mark.network
def test_real_resolve_host_for_tiktok() -> None:
    checked = check_link("https://www.tiktok.com/@someone/video/1", resolve_host)
    assert len(checked.addresses) >= 1
