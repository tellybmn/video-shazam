"""Validate user-supplied links before downloading to prevent SSRF."""

from __future__ import annotations

import ipaddress
import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

MAX_URL_LENGTH = 2048

# Only place to edit to add or remove a site. Hosts match exactly, so each
# subdomain needs its own entry. The owner approved these on Dec 24, 2026.
ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        # TikTok
        "tiktok.com",
        "www.tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
        # Instagram
        "instagram.com",
        "www.instagram.com",
        # YouTube
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
    }
)

_IPV6_GLOBAL_UNICAST = ipaddress.IPv6Network("2000::/3")
_IPV6_6TO4 = ipaddress.IPv6Network("2002::/16")


class UnsafeLinkError(ValueError):
    """Raised when a link fails safety validation."""


@dataclass(frozen=True)
class CheckedLink:
    """A validated link with its normalized host and resolved public IP addresses."""

    url: str
    host: str
    addresses: list[str]


def resolve_host(host: str) -> list[str]:
    """Resolve a host to a deduplicated list of IP address strings."""
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        # Suppress the OS error so host or network details never leak into logs.
        raise UnsafeLinkError("Could not resolve the site's address.") from None

    addresses: list[str] = []
    for info in infos:
        addr = info[4][0]
        if isinstance(addr, str) and addr not in addresses:
            addresses.append(addr)
    return addresses


def _is_public_ip(raw_address: str) -> bool:
    """Return True only when raw_address is a globally routable public IP."""
    try:
        ip = ipaddress.ip_address(raw_address)
    except ValueError:
        # Suppress the original error so resolved addresses never appear in logs.
        raise UnsafeLinkError("The site resolved to an invalid IP address.") from None

    # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1) so they are
    # checked against IPv4 loopback, private, and link-local ranges too.
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if isinstance(ip, ipaddress.IPv6Address):
        # Require standard global unicast (2000::/3) and block 6to4 (2002::/16),
        # which can embed private IPv4 addresses such as 127.0.0.1.
        if ip not in _IPV6_GLOBAL_UNICAST or ip in _IPV6_6TO4:
            return False

    # is_multicast must stay because global multicast addresses (e.g. 224.0.0.1)
    # report is_global=True in Python's ipaddress module.
    return ip.is_global and not ip.is_multicast


def _validate_url_structure(url: str) -> str:
    """Validate URL syntax, scheme, port, credentials, and host allowlist."""
    if not url or len(url) > MAX_URL_LENGTH:
        raise UnsafeLinkError("Link is empty or exceeds maximum allowed length.")

    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise UnsafeLinkError("Link contains invalid whitespace or control characters.")

    if "\\" in url:
        raise UnsafeLinkError("Links must not contain backslashes.")

    try:
        parsed = urlsplit(url)
    except ValueError:
        # Suppress the original error because it can repeat part of the link,
        # and links must never reach the logs.
        raise UnsafeLinkError("Link is not a valid URL.") from None

    if parsed.scheme.lower() != "https":
        raise UnsafeLinkError("Only https links are allowed.")

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise UnsafeLinkError("Links must not contain a username or password.")

    try:
        port = parsed.port
    except ValueError:
        # Suppress the original error because it can repeat part of the link,
        # and links must never reach the logs.
        raise UnsafeLinkError("Link contains an invalid port.") from None

    if port is not None and port != 443:
        raise UnsafeLinkError("Only the default https port (443) is allowed.")

    # Check for lookalike letters before lowercasing: Python lowercases some of
    # them to plain ones (the Kelvin sign U+212A becomes "k"), which hides them.
    if not parsed.netloc.isascii():
        raise UnsafeLinkError("The site name must use only plain English letters.")

    # hostname is already lowercase.
    host = parsed.hostname
    if host not in ALLOWED_HOSTS:
        raise UnsafeLinkError("This site isn't supported.")

    return host


def check_link(
    url: str,
    resolve: Callable[[str], list[str]],
) -> CheckedLink:
    """Validate a link and resolve its host to public IP addresses."""
    host = _validate_url_structure(url)
    addresses = resolve(host)

    if not addresses:
        raise UnsafeLinkError("This site's address could not be resolved.")

    for address in addresses:
        if not _is_public_ip(address):
            raise UnsafeLinkError("This site's address points to a private network.")

    logger.debug("Validated link host=%s addresses=%d", host, len(addresses))
    return CheckedLink(url=url, host=host, addresses=list(addresses))
