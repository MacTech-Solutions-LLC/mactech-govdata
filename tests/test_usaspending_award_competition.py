from __future__ import annotations

from datetime import date
from decimal import Decimal

import httpx
import pytest

from mactech_govdata.usaspending import AwardCompetition, UsaSpendingClient

# Recorded shape of a real award detail (trimmed), captured 2026-12-19.
DETAIL = {
    "id": 189955005,
    "generated_unique_award_id": "CONT_AWD_W912J726PA018_9700_-NONE-_-NONE-",
    "piid": "W912J726PA018",
    "total_obligation": 32536.78,
    "date_signed": "2026-08-06",
    "recipient": {"recipient_name": "PATRIOT ALLIED SOLUTIONS LLC", "recipient_uei": "GL4NLAG5LMK5"},
    "awarding_agency": {"office_agency_name": "W7M5 USPFO ACTIVITY ID ARNG"},
    "latest_transaction_contract_data": {
        "number_of_offers_received": "3",
        "extent_competed": "F",
        "extent_competed_description": "COMPETED UNDER SAP",
        "type_set_aside": "SDVOSBC",
        "type_set_aside_description": "SERVICE DISABLED VETERAN OWNED SMALL BUSINESS SET-ASIDE",
        "solicitation_procedures": "SP1",
        "naics": "541519",
        "product_or_service_code": "7B21",
    },
}


@pytest.mark.asyncio
async def test_award_competition_reads_offers_and_office() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json=DETAIL)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        a = await client.get_award_competition("CONT_AWD_W912J726PA018_9700_-NONE-_-NONE-")
    assert seen == ["/api/v2/awards/CONT_AWD_W912J726PA018_9700_-NONE-_-NONE-/"]
    assert isinstance(a, AwardCompetition)
    assert a.offers_received == 3 and a.set_aside == "SDVOSBC" and a.extent_competed == "F"
    assert a.office_code == "W912J7" and a.naics == "541519" and a.psc == "7B21"
    assert a.amount == Decimal("32536.78") and a.date_signed == date(2026, 8, 6)
    assert a.recipient_uei == "GL4NLAG5LMK5"


@pytest.mark.asyncio
async def test_blank_offers_stay_unknown() -> None:
    detail = {**DETAIL, "latest_transaction_contract_data": {**DETAIL["latest_transaction_contract_data"],
                                                             "number_of_offers_received": None}}

    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=detail))) as http:
        a = await UsaSpendingClient(http_client=http, min_request_interval_seconds=0).get_award_competition("x")
    assert a.offers_received is None
