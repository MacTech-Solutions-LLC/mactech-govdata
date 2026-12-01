"""Pure-function tests for SAM.gov link parsing and download-URL signing.

No network. The live counterparts are in test_sam_gov_client.py.

The signing tests are the load-bearing ones here. The bug they lock down —
`"api.sam.gov" in url` never matching the `sam.gov/api/prod/...` host that
resourceLinks actually use — was invisible in production for as long as it
existed, because the public majority of SAM attachments download fine without a
key. Nothing failed; the gated ones were just quietly missing.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from mactech_govdata.sam_gov import parse_sam_reference, sign_sam_url

# The shape resourceLinks actually arrive in, verified live 2026-08-02.
RESOURCE_LINK = (
    "https://sam.gov/api/prod/opps/v3/opportunities/resources/files/"
    "83d3b2451fcc47198b949cbd6ad147c3/download"
)
NOTICE_ID = "b6a502f8e06a4e73b0525bb8525ab452"


@pytest.mark.parametrize(
    "text",
    [
        f"https://sam.gov/opp/{NOTICE_ID}/view",
        f"https://sam.gov/opp/{NOTICE_ID}/view?keywords=cyber&sort=-relevance",
        f"https://sam.gov/workspace/contract/opp/{NOTICE_ID}/view",
        f"https://beta.sam.gov/opp/{NOTICE_ID}/view",
        # No scheme — people paste this off a printed page.
        f"sam.gov/opp/{NOTICE_ID}/view",
        # The description endpoint, which carries the id as a query param.
        f"https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid={NOTICE_ID}",
        # Bare id, and with surrounding whitespace from a sloppy copy.
        NOTICE_ID,
        f"  {NOTICE_ID}  ",
        NOTICE_ID.upper(),
    ],
)
def test_notice_id_is_recovered_from_every_url_shape(text: str) -> None:
    ref = parse_sam_reference(text)
    assert ref is not None
    assert ref.notice_id == NOTICE_ID
    assert ref.kind == "notice_id"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("36C10B26Q0557", "36C10B26Q0557"),
        ("N6852026Q1015", "N6852026Q1015"),
        ("W912DY-26-R-0001", "W912DY-26-R-0001"),
        ("36c10b26q0557", "36C10B26Q0557"),  # normalized upward
    ],
)
def test_solicitation_numbers_are_accepted(text: str, expected: str) -> None:
    ref = parse_sam_reference(text)
    assert ref is not None
    assert ref.solicitation_number == expected
    assert ref.kind == "solicitation_number"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "cyber",  # no digits — a word, not a number
        "123456",  # no letters — a NAICS code or a page number
        "some words that are not a link",
        "https://example.com/opp/whatever",
        "https://sam.gov/search/?index=opp&keywords=cyber",
        # The trap: a search URL whose keywords happen to contain a notice id.
        # Resolving this would silently add whatever the user was quoting.
        f"https://sam.gov/search/?keywords={NOTICE_ID}",
    ],
)
def test_unresolvable_input_returns_none(text: str) -> None:
    assert parse_sam_reference(text) is None


def test_sign_attaches_key_to_the_real_resource_link_host() -> None:
    """The regression test. `sam.gov` is not `api.sam.gov`."""
    signed = sign_sam_url(RESOURCE_LINK, "SAMKEY")
    assert parse_qs(urlparse(signed).query)["api_key"] == ["SAMKEY"]


def test_sign_replaces_the_null_placeholder_sam_sometimes_emits() -> None:
    """`api_key=null` is present, so a `"api_key=" in url` guard skips signing."""
    signed = sign_sam_url(f"{RESOURCE_LINK}?api_key=null&token=", "SAMKEY")
    params = parse_qs(urlparse(signed).query, keep_blank_values=True)
    assert params["api_key"] == ["SAMKEY"]
    assert params["token"] == [""]  # unrelated params survive


def test_sign_handles_api_sam_gov_too() -> None:
    signed = sign_sam_url(
        f"https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid={NOTICE_ID}", "SAMKEY"
    )
    params = parse_qs(urlparse(signed).query)
    assert params["api_key"] == ["SAMKEY"]
    assert params["noticeid"] == [NOTICE_ID]


def test_sign_never_leaks_the_key_to_a_third_party_host() -> None:
    """Attachments routinely link out to an agency's own site."""
    for url in (
        "https://www.dla.mil/attachments/sow.pdf",
        "https://notsam.gov/download",
        "https://sam.gov.evil.example/download",
    ):
        assert sign_sam_url(url, "SAMKEY") == url


def test_sign_without_a_key_is_a_no_op() -> None:
    assert sign_sam_url(RESOURCE_LINK, "") == RESOURCE_LINK
    assert sign_sam_url(RESOURCE_LINK, None) == RESOURCE_LINK
