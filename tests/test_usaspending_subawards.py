from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from mactech_govdata.usaspending import UsaSpendingClient

# Recorded shape of a real response (trimmed), captured 2026-12-01.
FIXTURE = {
    "spending_level": "subawards",
    "limit": 1,
    "results": [
        {
            "internal_id": "D24SP00008 - CO 7",
            "Sub-Award ID": "D24SP00008 - CO 7",
            "Sub-Awardee Name": "9TH DEGREE, LLC",
            "Sub-Recipient UEI": "G9X4UEEST7G4",
            "Sub-Award Date": "2026-09-18",
            "Sub-Award Amount": 5378123.98,
            "Prime Recipient Name": "DEFENSE SYSTEMS AND SOLUTIONS",
            "Prime Award ID": "W58RGZ24F0287",
            "Prime Award Recipient UEI": "NWKQVQED4C81",
            "Awarding Agency": "Department of Defense",
            "Sub-Recipient Location": {"state_code": "AL", "city_name": "HUNTSVILLE"},
            "NAICS": {"code": "336413", "description": "OTHER AIRCRAFT PARTS"},
            "prime_award_generated_internal_id": "CONT_AWD_W58RGZ24F0287_9700",
        }
    ],
    "page_metadata": {"page": 1, "hasNext": True},
}


async def test_search_subawards_builds_body_and_parses() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=FIXTURE)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        page = await client.search_subawards(
            naics_codes=["336413"],
            awarding_agency_name="Department of Defense",
            time_period_start=date(2026, 9, 1),
            time_period_end=date(2026, 11, 30),
            limit=1,
        )
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["subawards"] is True
    assert body["filters"]["naics_codes"] == ["336413"]
    row = page.results[0]
    assert row.subawardee_uei == "G9X4UEEST7G4"
    assert row.prime_recipient_uei == "NWKQVQED4C81"
    assert row.subaward_date == date(2026, 9, 18)
    assert page.page_metadata is not None and page.page_metadata.has_next


async def test_search_awards_date_type_passthrough() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        await client.search_awards(
            time_period_start=date(2026, 9, 1),
            time_period_end=date(2026, 9, 30),
            date_type="new_awards_only",
        )
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["filters"]["time_period"][0]["date_type"] == "new_awards_only"


async def test_retries_then_raises_on_persistent_5xx() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503)

    from mactech_govdata.usaspending.client import UsaSpendingRateLimitError

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        # Shrink the retry wait so the test is fast.
        import mactech_govdata.usaspending.client as mod

        orig = mod.wait_random_exponential
        mod.wait_random_exponential = lambda **_: (lambda _rs: 0)  # type: ignore[assignment,misc]
        try:
            with pytest.raises(UsaSpendingRateLimitError):
                await client.search_awards()
        finally:
            mod.wait_random_exponential = orig
    assert calls["n"] == 5


@pytest.mark.live
async def test_live_subawards() -> None:
    async with UsaSpendingClient(min_request_interval_seconds=0) as client:
        page = await client.search_subawards(
            awarding_agency_name="Department of Defense",
            time_period_start=date(2026, 6, 1),
            time_period_end=date(2026, 9, 30),
            limit=2,
        )
    assert page.results
