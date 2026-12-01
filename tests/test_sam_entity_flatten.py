"""Parsing of the SAM Entity Management payload.

Four independent defects in `_flatten` combined to report MacTech's own
Active SAM registration as "Invalid / not found" on the dashboard, which
blocked bidding, while also reporting "No set-aside certifications captured"
for a firm whose SDVOSB status was in the very same response.

Each of the four is pinned below against the real v4 payload shape. They
share a cause worth stating: every one was a guess about where a field lives,
and nothing compared the guess to a response.
"""

from __future__ import annotations

from mactech_govdata.sam_gov.entities import SamEntityClient

# Trimmed from a live api.sam.gov/entity-information/v4/entities response for
# UEI WED5NQH2Q8M8 on 2026-07-29. Structure is verbatim; only unused sections
# and PII-shaped fields are dropped.
LIVE_PAYLOAD = {
    "entityRegistration": {
        "samRegistered": "Yes",
        "ueiSAM": "WED5NQH2Q8M8",
        "cageCode": "186G3",
        "legalBusinessName": "MACTECH SOLUTIONS LLC",
        "dbaName": None,
        "registrationStatus": "Active",
        "registrationDate": "2026-01-09",
        "activationDate": "2026-07-20",
        "registrationExpirationDate": "2027-07-20",
        "lastUpdateDate": "2026-07-21",
    },
    "coreData": {
        "physicalAddress": {"city": "Cranston", "stateOrProvinceCode": "RI", "countryCode": "USA"},
        "businessTypes": {
            "businessTypeList": [
                {"businessTypeCode": "2X", "businessTypeDesc": "For Profit Organization"},
                {"businessTypeCode": "A5", "businessTypeDesc": "Veteran-Owned Business"},
                {"businessTypeCode": "LJ", "businessTypeDesc": "Limited Liability Company"},
                {
                    "businessTypeCode": "QF",
                    "businessTypeDesc": "Service-Disabled Veteran-Owned Business",
                },
            ],
            "sbaBusinessTypeList": [
                {
                    "sbaBusinessTypeCode": None,
                    "sbaBusinessTypeDesc": None,
                    "certificationEntryDate": None,
                    "certificationExitDate": None,
                }
            ],
        },
    },
    "assertions": {
        "goodsAndServices": {
            "naicsList": [
                {"naicsCode": "541519", "sbaSmallBusiness": "Y"},
                {"naicsCode": "541512", "sbaSmallBusiness": "Y"},
            ]
        }
    },
}


def _flatten(payload: dict) -> object:
    client = SamEntityClient(api_key="test-key")
    return client._flatten("WED5NQH2Q8M8", payload)


def test_registration_is_read_from_the_top_level_section() -> None:
    """entityRegistration is a sibling of coreData, not a child.

    Reading it from coreData yielded {} for every entity, so
    registration_status was None and normalised to "invalid".
    """
    p = _flatten(LIVE_PAYLOAD)
    assert p.registration_status == "Active"
    assert p.legal_business_name == "MACTECH SOLUTIONS LLC"
    assert p.cage_code == "186G3"


def test_expiration_uses_sams_actual_key() -> None:
    """SAM calls it registrationExpirationDate; "expirationDate" is not a key.

    An expired registration is precisely what the bid-eligibility gate is for,
    so reading None here disabled the check silently.
    """
    p = _flatten(LIVE_PAYLOAD)
    assert p.expiration_date == "2027-07-20"
    assert p.registration_date == "2026-01-09"


def test_business_types_survive_the_dict_shaped_container() -> None:
    """coreData.businessTypes is a dict of lists, not a list.

    The old code passed that dict to a loop guarded by isinstance(..., list),
    so every business type was dropped without error.
    """
    p = _flatten(LIVE_PAYLOAD)
    assert "Service-Disabled Veteran-Owned Business" in p.business_types_raw
    assert "Veteran-Owned Business" in p.business_types_raw


def test_sdvosb_is_derived_from_sams_wording() -> None:
    """SAM says "Service-Disabled Veteran-Owned Business" — no "Small".

    The short-code hints required "small business", so a correctly certified
    SDVOSB produced an empty set-aside list and the dashboard told the founder
    to enter it by hand.
    """
    p = _flatten(LIVE_PAYLOAD)
    assert "SDVOSB" in p.set_aside_short_codes
    assert "VOSB" in p.set_aside_short_codes


def test_null_sba_rows_do_not_become_empty_descriptions() -> None:
    """sbaBusinessTypeList is present but null-filled for non-SBA entities."""
    p = _flatten(LIVE_PAYLOAD)
    assert all(d for d in p.business_types_raw), "empty description leaked in"


def test_naics_are_collected() -> None:
    p = _flatten(LIVE_PAYLOAD)
    assert "541519" in p.naics_codes
    assert "541512" in p.naics_codes


def test_missing_sections_degrade_to_none_rather_than_raising() -> None:
    """A partial payload must not take down the daily verification task."""
    p = _flatten({"entityRegistration": {"ueiSAM": "X"}})
    assert p.registration_status is None
    assert p.business_types_raw == []
    assert p.set_aside_short_codes == []
