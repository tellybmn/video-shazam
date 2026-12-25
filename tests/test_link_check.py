"""Tests for link_check.py; test_link_safety.py holds the contract and this file covers the rest."""

import logging
import socket
import traceback
from dataclasses import FrozenInstanceError

import pytest

from video_shazam.link_check import (
    ALLOWED_HOSTS,
    CheckedLink,
    UnsafeLinkError,
    check_link,
    resolve_host,
)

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


# --- P1.16: the clean link that comes back -----------------------------------


@pytest.mark.parametrize(
    ("url", "clean_url"),
    [
        # Scheme and host are lowercased; the path and query keep their case.
        ("HTTPS://WWW.TikTok.com/@Some/video/1?A=B", "https://www.tiktok.com/@Some/video/1?A=B"),
        ("https://www.tiktok.com:443/@a/video/1", "https://www.tiktok.com/@a/video/1"),
        ("https://www.tiktok.com:/@a/video/1", "https://www.tiktok.com/@a/video/1"),
        ("https://youtube.com/watch?v=abc#t=5", "https://youtube.com/watch?v=abc"),
        ("https://youtu.be/abc#@evil.example/", "https://youtu.be/abc"),
        ("https://youtu.be:443/abc?t=5#x", "https://youtu.be/abc?t=5"),
        ("https://youtu.be", "https://youtu.be"),
        # Percent codes stay as they are: decoding them could change the link.
        ("https://youtu.be/a%2Fb%23c?q=%C3%A9", "https://youtu.be/a%2Fb%23c?q=%C3%A9"),
        # A path that looks like another site must stay a path on this one.
        ("https://youtu.be//evil.example/a", "https://youtu.be//evil.example/a"),
    ],
)
def test_returns_clean_link_and_addresses(url: str, clean_url: str) -> None:
    ipv6 = "2607:f8b0:4004:800::200e"
    checked = check_link(url, resolves_to(PUBLIC_IP, ipv6))
    assert checked.url == clean_url
    assert checked.addresses == [PUBLIC_IP, ipv6]
    # Checking a clean link again must change nothing.
    assert check_link(checked.url, resolves_to(PUBLIC_IP)).url == clean_url


# --- P1.16: more links that must be refused ----------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com/@some\u00e9/video/1",
        "https://www.youtube.com/watch?v=\u0430bc",
        "https://youtu.be/abc#\u00e9",
        "https://youtu.be/\ud800",  # half a character pair, which can't be encoded
        "https://youtu.be\uff0fabc",  # a wide slash that some tools turn into "/"
    ],
)
def test_refuses_non_ascii_anywhere(url: str) -> None:
    with pytest.raises(UnsafeLinkError, match="plain English"):
        check_link(url, resolves_to(PUBLIC_IP))


@pytest.mark.parametrize("value", [None, 0, 123, b"https://youtu.be/abc", ["https://youtu.be/abc"]])
def test_refuses_input_that_is_not_text(value: object) -> None:
    with pytest.raises(UnsafeLinkError, match="must be text"):
        check_link(value, resolves_to(PUBLIC_IP))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.tiktok.com/video/1",  # a subdomain that isn't listed
        "https://m.tiktok.com/v/1",  # the owner said to keep this one refused
        "https://www.tiktok.com./video/1",  # trailing dot
    ],
)
def test_refuses_hosts_that_do_not_match_exactly(url: str) -> None:
    with pytest.raises(UnsafeLinkError, match="isn't supported"):
        check_link(url, resolves_to(PUBLIC_IP))


@pytest.mark.parametrize("url", ["https://youtu.be/a\x00b", "https://youtu.be\x00.evil.example/"])
def test_refuses_nul_character(url: str) -> None:
    with pytest.raises(UnsafeLinkError, match="control characters"):
        check_link(url, resolves_to(PUBLIC_IP))


def test_refuses_private_address_listed_before_a_public_one() -> None:
    with pytest.raises(UnsafeLinkError, match="private network"):
        check_link("https://youtu.be/abc", resolves_to("10.0.0.5", PUBLIC_IP))


def test_allowed_hosts_are_exactly_the_approved_ones() -> None:
    # A new site needs the owner's yes, so adding one has to fail here first.
    assert ALLOWED_HOSTS == {
        "tiktok.com",
        "www.tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
        "instagram.com",
        "www.instagram.com",
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
    }


# --- P1.16: nothing about the link leaks -------------------------------------


def test_logs_never_contain_the_link(caplog: pytest.LogCaptureFixture) -> None:
    accepted = "https://youtu.be/secret-clip?si=secret-token#secret-part"
    refused = "https://secret-host.example/secret-clip"
    with caplog.at_level(logging.DEBUG):
        check_link(accepted, resolves_to(PUBLIC_IP))
        with pytest.raises(UnsafeLinkError):
            check_link(refused, resolves_to(PUBLIC_IP))
        with pytest.raises(UnsafeLinkError):
            check_link(accepted, resolves_to("10.0.0.5"))
    # The accepted link logs one line, so this test can't pass on silence.
    assert "Validated link" in caplog.text
    assert "secret" not in caplog.text
    assert PUBLIC_IP not in caplog.text
    assert "10.0.0.5" not in caplog.text


def printed_error(error: BaseException) -> str:
    """Return what a crash would print, chained errors included, without source lines."""
    lines = traceback.TracebackException.from_exception(error)
    parts = [str(error)]
    while lines.__cause__ or (lines.__context__ and not lines.__suppress_context__):
        lines = lines.__cause__ or lines.__context__
        parts.append(str(lines))
    return "\n".join(parts)


@pytest.mark.parametrize("port", ["secretport", "987654"])
def test_port_error_does_not_leak(port: str) -> None:
    with pytest.raises(UnsafeLinkError, match="invalid port") as caught:
        check_link(f"https://youtu.be:{port}/abc", resolves_to(PUBLIC_IP))
    assert port not in printed_error(caught.value)


def test_invalid_ip_error_does_not_leak() -> None:
    with pytest.raises(UnsafeLinkError, match="invalid IP") as caught:
        check_link("https://youtu.be/abc", resolves_to("secret-address"))
    assert "secret-address" not in printed_error(caught.value)


def test_dns_error_does_not_leak(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_getaddrinfo(*args: object, **kwargs: object) -> list[object]:
        raise socket.gaierror("secret-resolver failed for youtu.be")

    monkeypatch.setattr(socket, "getaddrinfo", failing_getaddrinfo)
    with pytest.raises(UnsafeLinkError, match="Could not resolve") as caught:
        check_link("https://youtu.be/abc", resolve_host)
    printed = printed_error(caught.value)
    assert "secret-resolver" not in printed
    assert "youtu.be" not in printed


@pytest.mark.network
def test_real_resolve_host_for_tiktok() -> None:
    checked = check_link("https://www.tiktok.com/@someone/video/1", resolve_host)
    assert len(checked.addresses) >= 1
