"""Contract test: every name CaptureOS imports must stay importable.

The list is the union of names CaptureOS imported from
mactech_integrations.{sam_gov,usaspending,sec_edgar} at extraction time.
Removing or renaming any of them is a breaking change (major version).
"""

from __future__ import annotations

import importlib

import pytest

CONTRACT: dict[str, list[str]] = {
    "mactech_govdata.usaspending": [
        "UsaSpendingClient",
        "AwardCompetition",
        "AwardSearchPage",
        "AwardSearchResult",
        "RecipientProfile",
        "RecipientSearchHit",
        "RecipientSearchPage",
        "SubawardSearchPage",
        "SubawardSearchResult",
    ],
    "mactech_govdata.sam_gov": [
        "SamGovOpportunitiesClient",
        "SamEntityClient",
        "parse_sam_reference",
        "sign_sam_url",
    ],
    "mactech_govdata.sec_edgar": [],
}


@pytest.mark.parametrize("module", sorted(CONTRACT))
def test_module_exports(module: str) -> None:
    mod = importlib.import_module(module)
    for name in CONTRACT[module]:
        assert hasattr(mod, name), f"{module}.{name} missing"
    # Every name the package itself declares public must resolve.
    for name in getattr(mod, "__all__", []):
        assert hasattr(mod, name), f"{module}.__all__ lists missing {name}"


def test_search_awards_signature_backward_compatible() -> None:
    import inspect

    from mactech_govdata.usaspending import UsaSpendingClient

    params = inspect.signature(UsaSpendingClient.search_awards).parameters
    for p in (
        "naics_codes",
        "awarding_agency_name",
        "time_period_start",
        "time_period_end",
        "award_type_codes",
        "award_amount_min",
        "recipient_uei",
        "fields",
        "sort",
        "order",
        "limit",
        "page",
    ):
        assert p in params
    # New parameters must be keyword-only with defaults.
    assert params["date_type"].default is None
    assert params["keywords"].default is None
