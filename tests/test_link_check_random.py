"""Random-input tests for link_check.py, made with Hypothesis.

The other link tests each try a link that somebody thought of. Here, Hypothesis makes up
hundreds of links for each test and checks a rule that must hold for every one of them.
When a link breaks the rule, Hypothesis keeps simplifying it and prints the smallest link
that still breaks it. To fix a bug found this way, first copy that small link into
test_link_check.py as a normal test, so it's tried on every run from then on.

A "strategy" (`st.something`) is a recipe for making random values. `@given` runs a test
once for each value it makes. Nothing here uses the network, and every link is made up.

On your computer, every run tries new links. On GitHub, Hypothesis makes the same links each
time, so a pull request can't fail because of a link that has nothing to do with it.
"""

import logging
import traceback

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from video_shazam.link_check import ALLOWED_HOSTS, CheckedLink, UnsafeLinkError, check_link

# No time limit for a single link: a busy computer could go over it for no real reason.
many_links = settings(max_examples=200, deadline=None)

PUBLIC_IP = "142.250.80.46"

# Written out here instead of taken from link_check.py, so a mistake there can't hide here.
PRIVATE_IPV4_RANGES = [
    "0.0.0.0/8",  # "this network"
    "10.0.0.0/8",  # private
    "100.64.0.0/10",  # carrier-grade NAT
    "127.0.0.0/8",  # this computer
    "169.254.0.0/16",  # link-local, with the cloud metadata service
    "172.16.0.0/12",  # private
    "192.168.0.0/16",  # private, like a home router
    "198.18.0.0/15",  # network speed tests
    "224.0.0.0/4",  # multicast
    "240.0.0.0/4",  # reserved
]
PRIVATE_IPV6_RANGES = [
    "::/8",  # this computer (::1), and old ways to wrap an IPv4 address
    "64:ff9b::/96",  # wraps an IPv4 address
    "2001::/32",  # Teredo, wraps an IPv4 address
    "2001:db8::/32",  # only for examples in documents
    "2002::/16",  # 6to4, wraps an IPv4 address
    "fc00::/7",  # private
    "fe80::/10",  # link-local
    "ff00::/8",  # multicast
]


# --- Recipes for random links and addresses ----------------------------------

# st.text() leaves out half character pairs (surrogates) unless it's given st.characters().
any_character = st.characters()
any_text = st.text(any_character)
hosts = st.sampled_from(sorted(ALLOWED_HOSTS))

# Every visible ASCII character except the backslash, which is always refused. Percent codes
# for "/", "#", "@" and a new line are mixed in, because nothing may decode them.
visible_character = st.characters(min_codepoint=33, max_codepoint=126, exclude_characters="\\")
percent_code = st.sampled_from(["%2F", "%23", "%40", "%0A"])
link_text = st.lists(visible_character | percent_code).map("".join)
paths = link_text.map(lambda text: "/" + text.replace("?", "").replace("#", ""))
queries = link_text.map(lambda text: "?" + text.replace("#", ""))
fragments = link_text.map(lambda text: "#" + text)


@st.composite
def good_links(draw: st.DrawFn) -> tuple[str, str]:
    """Make a link that must be accepted, and the clean link that must come back."""
    host = draw(hosts)
    path = draw(st.just("") | paths)
    query = draw(st.just("") | queries)
    fragment = draw(st.just("") | fragments)

    scheme = draw(st.sampled_from(["https", "HTTPS", "hTtPs"]))
    typed_host = draw(st.sampled_from([host, host.upper(), host.title()]))
    port = draw(st.sampled_from(["", ":", ":443"]))

    link = f"{scheme}://{typed_host}{port}{path}{query}{fragment}"
    # A "?" with nothing after it is dropped.
    clean_link = f"https://{host}{path}{query if query != '?' else ''}"
    return link, clean_link


@st.composite
def messy_links(draw: st.DrawFn) -> str:
    """Make something close to a link, where any part can be wrong.

    Plain random text almost never looks like a link, so it would only test the first
    check. These get further in.
    """
    scheme = draw(st.sampled_from(["https://"] * 4 + ["http://", "https:", "https:///", "//", ""]))
    login = draw(st.sampled_from([""] * 4 + ["@", "user@", "user:pass@", "evil.example@"]))
    host = draw(hosts | st.sampled_from(["[::1]", "[bad", "127.0.0.1", "youtu.be."]) | any_text)
    port = draw(st.sampled_from([""] * 4 + [":", ":443", ":80", ":99999", ":port"]))
    link = scheme + login + host + port + draw(link_text)

    if draw(st.booleans()):
        position = draw(st.integers(0, len(link)))
        link = link[:position] + draw(any_character) + link[position:]
    return link


def addresses_in(ranges: list[str]) -> st.SearchStrategy[str]:
    """Make random addresses from these ranges."""
    return st.sampled_from(ranges).flatmap(lambda net: st.ip_addresses(network=net)).map(str)


def inside_ipv6(ipv4_address: str) -> str:
    """Write an IPv4 address the IPv6 way, which must not hide a private one."""
    return f"::ffff:{ipv4_address}"


private_ipv4 = addresses_in(PRIVATE_IPV4_RANGES)
private_addresses = private_ipv4 | private_ipv4.map(inside_ipv6) | addresses_in(PRIVATE_IPV6_RANGES)
# Two ranges that belong to Google, so every address in them is public.
public_ipv4 = addresses_in(["142.250.0.0/15"])
public_addresses = public_ipv4 | public_ipv4.map(inside_ipv6) | addresses_in(["2607:f8b0::/32"])


def resolves_to(*addresses: str):
    """Make a fake DNS lookup that returns the given addresses."""

    def resolve(host: str) -> list[str]:
        return list(addresses)

    return resolve


# --- Whatever comes in -------------------------------------------------------


@many_links
@given(
    link=messy_links() | any_text | st.none() | st.integers() | st.binary(),
    addresses=st.lists(public_addresses | private_addresses | any_text, max_size=3),
)
def test_any_input_is_accepted_or_refused(link: object, addresses: list[str]) -> None:
    # Any other error would fail this test: it would crash the app instead of refusing.
    try:
        checked = check_link(link, resolves_to(*addresses))  # type: ignore[arg-type]
    except UnsafeLinkError:
        return
    assert isinstance(checked, CheckedLink)
    # An accepted link always has an address, or the caller would look it up again, unchecked.
    assert addresses
    assert checked.addresses == addresses


@many_links
@given(link=messy_links() | good_links().map(lambda pair: pair[0]))
def test_accepted_links_are_always_clean(link: str) -> None:
    looked_up: list[str] = []

    def resolve(host: str) -> list[str]:
        looked_up.append(host)
        return [PUBLIC_IP]

    try:
        checked = check_link(link, resolve)
    except UnsafeLinkError:
        # A refused link must not cause a DNS lookup.
        assert looked_up == []
        return

    assert checked.host in ALLOWED_HOSTS
    assert looked_up == [checked.host]
    # Right after the host comes the path, the query or nothing: no login and no port.
    assert checked.url.startswith(f"https://{checked.host}")
    rest = checked.url.removeprefix(f"https://{checked.host}")
    assert rest == "" or rest[0] in "/?"
    assert "#" not in rest
    assert "\\" not in rest
    assert all("!" <= character <= "~" for character in rest)
    # Checking the clean link again must change nothing.
    assert check_link(checked.url, resolve) == checked


# --- Good links --------------------------------------------------------------


@many_links
@given(pair=good_links(), addresses=st.lists(public_addresses, min_size=1, max_size=4))
def test_good_links_come_back_clean(pair: tuple[str, str], addresses: list[str]) -> None:
    link, clean_link = pair
    checked = check_link(link, resolves_to(*addresses))
    assert checked.url == clean_link
    assert checked.addresses == addresses


# --- Good links with one thing wrong -----------------------------------------


def assert_refused(link: str, reason: str) -> None:
    with pytest.raises(UnsafeLinkError, match=reason):
        check_link(link, resolves_to(PUBLIC_IP))


@many_links
@given(
    pair=good_links(),
    # Control characters and the space, then DEL and everything that isn't ASCII.
    character=st.characters(max_codepoint=32) | st.characters(min_codepoint=127) | st.just("\\"),
    data=st.data(),
)
def test_refuses_a_forbidden_character_anywhere(
    pair: tuple[str, str], character: str, data: st.DataObject
) -> None:
    link = pair[0]
    position = data.draw(st.integers(0, len(link)))
    assert_refused(link[:position] + character + link[position:], "contain|plain English")


@many_links
@given(host=hosts, path=paths, scheme=st.text("HTPShtpsaxy019+.-"))
def test_refuses_every_other_scheme(host: str, path: str, scheme: str) -> None:
    if scheme.lower() != "https":
        assert_refused(f"{scheme}://{host}{path}", "Only https")


@many_links
@given(host=hosts, path=paths, port=st.integers(0, 99999).filter(lambda port: port != 443))
def test_refuses_every_other_port(host: str, path: str, port: int) -> None:
    assert_refused(f"https://{host}:{port}{path}", "port")


@many_links
@given(host=hosts, path=paths, login=st.text("abcXYZ019.:@%-_"))
def test_refuses_every_login(host: str, path: str, login: str) -> None:
    assert_refused(f"https://{login}@{host}{path}", "username or password")


@many_links
@given(
    host=hosts,
    extra=st.sampled_from([".", "evil.", ".evil.example"]) | st.text("abcxyz019-.", min_size=1),
    data=st.data(),
    path=paths,
)
def test_refuses_every_other_host(host: str, extra: str, data: st.DataObject, path: str) -> None:
    # An approved host with something added at the start, in the middle or at the end.
    position = data.draw(st.sampled_from([0, len(host) // 2, len(host)]))
    other_host = host[:position] + extra + host[position:]
    if other_host not in ALLOWED_HOSTS:
        assert_refused(f"https://{other_host}{path}", "isn't supported")


# --- Private addresses -------------------------------------------------------


@many_links
@given(
    host=hosts,
    before=st.lists(public_addresses, max_size=3),
    private_address=private_addresses,
    after=st.lists(public_addresses, max_size=3),
)
def test_one_private_address_is_enough_to_refuse(
    host: str, before: list[str], private_address: str, after: list[str]
) -> None:
    with pytest.raises(UnsafeLinkError, match="private network"):
        check_link(f"https://{host}/", resolves_to(*before, private_address, *after))


# --- Nothing about the link leaks --------------------------------------------

MARKER = "leakme"  # put in every part of the link, so it shows up if any part leaks


# caplog is shared by all the links in one run, which Hypothesis warns about.
# It's safe here because the test clears it for each link.
@settings(many_links, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    scheme=st.sampled_from(["https://"] * 4 + ["http://", f"{MARKER}://", ""]),
    login=st.sampled_from([""] * 4 + [f"{MARKER}@", f"user:{MARKER}@"]),
    host=hosts | st.sampled_from([f"{MARKER}.example", f"[{MARKER}", f"[{MARKER}]"]),
    port=st.sampled_from([""] * 4 + [f":{MARKER}", ":443"]),
    rest=link_text,
    address=public_addresses | private_addresses | st.just(MARKER),
)
def test_errors_and_logs_never_repeat_the_link(
    caplog: pytest.LogCaptureFixture,
    scheme: str,
    login: str,
    host: str,
    port: str,
    rest: str,
    address: str,
) -> None:
    caplog.clear()
    link = f"{scheme}{login}{host}{port}/{MARKER}?{MARKER}{rest}#{MARKER}"
    printed = ""
    with caplog.at_level(logging.DEBUG):
        try:
            check_link(link, resolves_to(address))
        except UnsafeLinkError as error:
            # What a crash would print, with any earlier error that caused this one.
            printed = "".join(traceback.format_exception(error))
    assert MARKER not in printed.lower()
    assert MARKER not in caplog.text.lower()
