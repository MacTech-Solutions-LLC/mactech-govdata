import httpx
import pytest

from mactech_govdata.usaspending.client import UsaSpendingClient, _psc_path


def test_psc_paths() -> None:
    assert _psc_path("R") == ["Service", "R"]
    assert _psc_path("r4") == ["Service", "R", "R4"]
    assert _psc_path("R425") == ["Service", "R", "R4", "R425"]
    assert _psc_path("7030") == ["Product", "70", "7030"]
    with pytest.raises(ValueError):
        _psc_path(" ")


async def test_psc_filter_sent() -> None:
    seen = {}

    def handler(r: httpx.Request) -> httpx.Response:
        import json
        seen.update(json.loads(r.content))
        return httpx.Response(200, json={"results": [], "page_metadata": {"page": 1, "hasNext": False}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        c = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        await c.search_awards(psc_prefixes=["R4", "D3"], sort="End Date")
    assert seen["filters"]["psc_codes"] == {"require": [["Service", "R", "R4"], ["Service", "D", "D3"]]}
    assert seen["sort"] == "End Date"


async def test_set_aside_filter_sent() -> None:
    seen = {}

    def handler(r: httpx.Request) -> httpx.Response:
        import json
        seen.update(json.loads(r.content))
        return httpx.Response(200, json={"results": [], "page_metadata": {"page": 1, "hasNext": False}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        c = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        await c.search_awards(set_aside_type_codes=["sdvosbc", " SDVOSBS "])
        assert seen["filters"]["set_aside_type_codes"] == ["SDVOSBC", "SDVOSBS"]
        seen.clear()
        await c.search_awards()
    assert "set_aside_type_codes" not in seen["filters"]


def test_contract_date_fields() -> None:
    from mactech_govdata.usaspending.models import AwardSearchResult
    r = AwardSearchResult.model_validate({"Start Date": "2023-01-01", "End Date": "2027-09-30",
                                          "Place of Performance State Code": "VA"})
    assert str(r.end_date) == "2027-09-30" and r.pop_state_code == "VA" and str(r.start_date) == "2023-01-01"


def test_award_obligation_date_location_and_raw_row() -> None:
    import asyncio

    import httpx

    from mactech_govdata.usaspending.client import UsaSpendingClient

    row = {"Award ID": "W912QR21C0027", "Recipient Name": "WALSH - TURNER JV II", "Base Obligation Date": "2021-08-17",
           "Last Modified Date": "2026-08-03 16:07:42", "Recipient Location": {"state_code": "IL", "country_name": "UNITED STATES"},
           "Some New Field": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [row], "page_metadata": {"page": 1, "hasNext": False}})

    async def go() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            page = await UsaSpendingClient(http_client=http, min_request_interval_seconds=0).search_awards()
        r = page.results[0]
        assert str(r.base_obligation_date) == "2021-08-17" and r.recipient_location == row["Recipient Location"]
        assert r.last_modified_date == "2026-08-03 16:07:42" and r.raw is not None and r.raw["Some New Field"] == 1

    asyncio.run(go())


async def test_place_of_performance_state_filter_sent() -> None:
    seen = {}

    def handler(r: httpx.Request) -> httpx.Response:
        import json
        seen.update(json.loads(r.content))
        return httpx.Response(200, json={"results": [], "page_metadata": {"page": 1, "hasNext": False}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        c = UsaSpendingClient(http_client=http, min_request_interval_seconds=0)
        await c.search_awards(place_of_performance_states=["ga", " ", "VA"])
    assert seen["filters"]["place_of_performance_locations"] == [
        {"country": "USA", "state": "GA"}, {"country": "USA", "state": "VA"}]
