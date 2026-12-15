"""Safety tests for the link check, written before the code (step P1.15).

The link check is the first thing every shared link goes through, before
anything is downloaded. It's the fix for the top risk in
docs/threat-model.md: server-side request forgery (SSRF), where a link
tricks the server into fetching an internal address.

`video_shazam/link_check.py` doesn't exist yet, so this whole file is
skipped and CI stays green. When P1.15 adds the module, these tests start
running and must all pass. Don't change a test to make the code pass;
change the code.

The contract the module must meet:

    check_link(url: str, resolve: Callable[[str], list[str]]) -> CheckedLink

- `resolve(host)` returns the host's IP addresses as strings. Tests pass a
  fake one, so no test touches the network.
- `CheckedLink` has `url`, `host` and `addresses` (the resolved IPs the
  downloader must connect to, so DNS can't change its answer in between).
- Anything unsafe raises `UnsafeLinkError` with a message saying why.
- The downloader calls `check_link` again on every redirect target.
"""

import pytest

link_check = pytest.importorskip(
    "video_shazam.link_check",
    reason="P1.15: video_shazam/link_check.py isn't written yet",
)

PUBLIC_IP = "142.250.80.46"


def resolves_to(*addresses: str):
    """Make a fake DNS lookup that answers every host with these addresses."""

    def resolve(host: str) -> list[str]:
        return list(addresses)

    return resolve


public_dns = resolves_to(PUBLIC_IP)


def assert_refused(url: str, resolve=public_dns) -> None:
    with pytest.raises(link_check.UnsafeLinkError):
        link_check.check_link(url, resolve)


# --- Links that must be accepted ---------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com/@someone/video/7300000000000000000",
        "https://vm.tiktok.com/ZMabc123/",
        "https://www.instagram.com/reel/Cabc123/",
        "https://www.youtube.com/shorts/abc123",
        "https://youtube.com/watch?v=abc123",
        "https://m.youtube.com/watch?v=abc123",
        "https://youtu.be/abc123",
        "HTTPS://WWW.TIKTOK.COM/@someone/video/1",
    ],
)
def test_accepts_supported_links(url: str) -> None:
    checked = link_check.check_link(url, public_dns)
    assert checked.addresses == [PUBLIC_IP]


def test_returns_lowercase_host() -> None:
    checked = link_check.check_link("https://WWW.TikTok.com/@a/video/1", public_dns)
    assert checked.host == "www.tiktok.com"


# --- Only https on the default port ------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://www.tiktok.com/@someone/video/1",
        "ftp://www.tiktok.com/file",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:text/plain,hello",
        "www.tiktok.com/@someone/video/1",
        "",
    ],
)
def test_refuses_anything_but_https(url: str) -> None:
    assert_refused(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com:8080/@someone/video/1",
        "https://www.tiktok.com:22/",
    ],
)
def test_refuses_unusual_ports(url: str) -> None:
    assert_refused(url)


# --- Only hosts on the allowlist ---------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/video.mp4",
        "https://eviltiktok.com/video/1",
        "https://tiktok.com.evil.example/video/1",
        "https://www.youtube.com.evil.example/watch?v=1",
        "https://youtube.co/watch?v=1",
        # Lookalike letters: the "о" here is Cyrillic, not Latin.
        "https://www.tiktоk.com/@someone/video/1",
        "https://xn--tiktk-hye.com/",
    ],
)
def test_refuses_hosts_off_the_allowlist(url: str) -> None:
    assert_refused(url)


@pytest.mark.parametrize(
    "url",
    [
        # Everything before @ is a username, so the real host is evil.example.
        "https://www.tiktok.com@evil.example/video/1",
        "https://user:pass@www.tiktok.com/video/1",
    ],
)
def test_refuses_usernames_in_links(url: str) -> None:
    assert_refused(url)


def test_refuses_very_long_links() -> None:
    assert_refused("https://www.tiktok.com/" + "a" * 3000)


# --- IP addresses written straight into the link -----------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://2130706433/",  # 127.0.0.1 written as one number
        "https://0x7f.0.0.1/",  # 127.0.0.1 written in hex
    ],
)
def test_refuses_ip_addresses_as_hosts(url: str) -> None:
    assert_refused(url)


# --- Allowed host names that resolve to private addresses --------------------


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",  # loopback
        "10.0.0.5",  # private
        "172.16.0.1",  # private
        "192.168.1.1",  # private, like a home router
        "169.254.169.254",  # link-local: cloud metadata service
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",  # "this host"
        "224.0.0.1",  # multicast
        "::1",  # IPv6 loopback
        "fc00::1",  # IPv6 private
        "fe80::1",  # IPv6 link-local
        "::ffff:127.0.0.1",  # IPv4 loopback hidden inside IPv6
    ],
)
def test_refuses_hosts_that_resolve_to_internal_addresses(address: str) -> None:
    assert_refused("https://www.tiktok.com/@someone/video/1", resolves_to(address))


def test_refuses_if_any_resolved_address_is_internal() -> None:
    # DNS can return several addresses; one bad one is enough to refuse.
    assert_refused(
        "https://www.tiktok.com/@someone/video/1",
        resolves_to(PUBLIC_IP, "10.0.0.5"),
    )


def test_refuses_hosts_that_do_not_resolve() -> None:
    assert_refused("https://www.tiktok.com/@someone/video/1", resolves_to())
