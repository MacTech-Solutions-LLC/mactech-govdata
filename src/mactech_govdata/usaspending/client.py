"""USASpending.gov API client (no auth, polite throttle).

Implementation rules per docs/USASPENDING_API.md:
  - No API key. Set User-Agent for traceability.
  - Throttle to 1 req/sec, exponential backoff with jitter on 429/5xx.
  - Date format ISO YYYY-MM-DD (not SAM's MM/dd/yyyy).
  - Pagination: page-based for first 10 pages, then cursor-based.
  - Idempotent upsert key on `generated_internal_id`, never `internal_id`.

Phase 1 Week 3 surfaces:
  - search_awards         POST /search/spending_by_award/
  - search_recipient      POST /recipient/
  - get_recipient_profile GET  /recipient/duns/<HASH>/

Subaward + IDV endpoints are designed in the doc but deferred until Phase
2 / 3 when those workflows actually fire.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any, Final

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from mactech_govdata.usaspending.models import (
    AwardCompetition,
    AwardSearchPage,
    RecipientProfile,
    RecipientSearchPage,
    SubawardSearchPage,
    award_competition_from_detail,
)

log = logging.getLogger(__name__)

DEFAULT_BASE_URL: Final = "https://api.usaspending.gov/api/v2"
DEFAULT_USER_AGENT: Final = "MacTechCaptureOS/0.1 (+https://www.mactechsolutionsllc.com)"
DEFAULT_TIMEOUT: Final = httpx.Timeout(60.0, connect=10.0)
# USASpending's /search/spending_by_award/ requires award_type_codes on every
# call — it determines the response shape (contracts vs grants vs loans). For
# MacTech (DoD-focused) the relevant codes are the four contract types.
DEFAULT_AWARD_TYPE_CODES: Final[tuple[str, ...]] = ("A", "B", "C", "D")
DEFAULT_FIELDS: Final[tuple[str, ...]] = (
    "Award ID",
    "Recipient Name",
    "Recipient UEI",
    "Award Amount",
    "Period of Performance Start Date",
    "Period of Performance Current End Date",
    "Description",
    "Awarding Agency",
    "Awarding Sub Agency",
    "Contract Award Type",
    "NAICS",
    "PSC",
)


DEFAULT_SUBAWARD_FIELDS: Final[tuple[str, ...]] = (
    "Sub-Award ID",
    "Sub-Awardee Name",
    "Sub-Recipient UEI",
    "Sub-Award Date",
    "Sub-Award Amount",
    "Sub-Award Description",
    "Sub-Recipient Location",
    "Prime Recipient Name",
    "Prime Award ID",
    "Prime Award Recipient UEI",
    "Awarding Agency",
    "Awarding Sub Agency",
    "NAICS",
)


class UsaSpendingError(Exception):
    pass


class UsaSpendingRateLimitError(UsaSpendingError):
    pass


def _psc_path(prefix: str) -> list[str]:
    """Tree path for a service PSC prefix: "R" -> [Service, R]; "R4" -> [Service, R, R4];
    "R425" -> [Service, R, R4, R425]. Product codes (numeric) use the Product branch."""
    p = prefix.strip().upper()
    if not p:
        raise ValueError("empty PSC prefix")
    root = "Product" if p[0].isdigit() else "Service"
    if root == "Product":
        return [root, p[:2], *([p] if len(p) > 2 else [])]
    return [root, *[p[:i] for i in range(1, min(len(p), 2) + 1)], *([p] if len(p) > 2 else [])]


class UsaSpendingClient:
    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
        http_client: httpx.AsyncClient | None = None,
        min_request_interval_seconds: float = 1.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            timeout=timeout, headers={"User-Agent": user_agent}
        )
        self._min_interval = min_request_interval_seconds
        self._lock = asyncio.Lock()
        self._last_request_at = 0.0

    async def __aenter__(self) -> UsaSpendingClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def _throttled_post(self, path: str, json: dict[str, Any]) -> httpx.Response:
        return await self._throttled("POST", path, json=json)

    async def _throttled_get(self, path: str) -> httpx.Response:
        return await self._throttled("GET", path)

    async def _throttled(
        self, method: str, path: str, *, json: dict[str, Any] | None = None
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(5),
            wait=wait_random_exponential(multiplier=1, max=60),
            retry=retry_if_exception_type((httpx.TransportError, UsaSpendingRateLimitError)),
            reraise=True,
        ):
            with attempt:
                # Hold the lock just long enough to space requests; do not block
                # other coroutines through the entire HTTP round-trip.
                async with self._lock:
                    elapsed = asyncio.get_event_loop().time() - self._last_request_at
                    if elapsed < self._min_interval:
                        await asyncio.sleep(self._min_interval - elapsed)
                    self._last_request_at = asyncio.get_event_loop().time()
                resp = await self._http.request(method, url, json=json)
                if resp.status_code == 429:
                    log.warning("usaspending 429 — backing off")
                    raise UsaSpendingRateLimitError("rate limited")
                if 500 <= resp.status_code < 600:
                    log.warning("usaspending %s — retrying", resp.status_code)
                    raise UsaSpendingRateLimitError(f"server error {resp.status_code}")
                if resp.status_code >= 400:
                    raise UsaSpendingError(
                        f"usaspending error {resp.status_code}: {resp.text[:200]}"
                    )
                return resp
        raise UsaSpendingError("unreachable")  # pragma: no cover

    async def search_awards(
        self,
        *,
        naics_codes: list[str] | None = None,
        awarding_agency_name: str | None = None,
        time_period_start: date | None = None,
        time_period_end: date | None = None,
        award_type_codes: list[str] | None = None,
        award_amount_min: int | None = None,
        recipient_uei: str | None = None,
        fields: list[str] | None = None,
        date_type: str | None = None,
        keywords: list[str] | None = None,
        psc_prefixes: list[str] | None = None,
        set_aside_type_codes: list[str] | None = None,
        place_of_performance_states: list[str] | None = None,
        sort: str = "Award Amount",  # valid USASpending sort key (PoP date is response-only)
        order: str = "desc",
        limit: int = 25,
        page: int = 1,
    ) -> AwardSearchPage:
        body: dict[str, Any] = {
            "filters": {},
            "fields": list(fields or DEFAULT_FIELDS),
            "limit": limit,
            "page": page,
            "sort": sort,
            "order": order,
        }
        f = body["filters"]
        if naics_codes:
            f["naics_codes"] = list(naics_codes)
        if awarding_agency_name:
            f["agencies"] = [{"type": "awarding", "tier": "toptier", "name": awarding_agency_name}]
        if time_period_start and time_period_end:
            period: dict[str, str] = {
                "start_date": time_period_start.isoformat(),
                "end_date": time_period_end.isoformat(),
            }
            if date_type:
                period["date_type"] = date_type
            f["time_period"] = [period]
        f["award_type_codes"] = list(award_type_codes or DEFAULT_AWARD_TYPE_CODES)
        if award_amount_min is not None:
            f["award_amounts"] = [{"lower_bound": award_amount_min}]
        if recipient_uei:
            f["recipient_search_text"] = [recipient_uei]
        if keywords:
            f["keywords"] = list(keywords)
        if psc_prefixes:
            # PSC tree filter: "R" (professional support), "R4", "D3" (IT) ... Codes
            # under "Service" are matched by prefix through the tree path.
            f["psc_codes"] = {"require": [_psc_path(p) for p in psc_prefixes]}
        if set_aside_type_codes:
            # FPDS "type of set aside" codes, e.g. SDVOSBC (SDVOSB set-aside),
            # SDVOSBS (SDVOSB sole source), VSA / VSS (VA veteran set-asides).
            f["set_aside_type_codes"] = [c.strip().upper() for c in set_aside_type_codes if c.strip()]
        if place_of_performance_states:
            # Where the work is done, by U.S. state code ("GA", "VA").
            f["place_of_performance_locations"] = [
                {"country": "USA", "state": st.strip().upper()} for st in place_of_performance_states if st.strip()
            ]

        resp = await self._throttled_post("/search/spending_by_award/", json=body)
        data = resp.json()
        out = AwardSearchPage.model_validate(data)
        # Keep each row as returned: a field this model does not name yet is still readable.
        for result, row in zip(out.results, data.get("results") or [], strict=False):
            if isinstance(row, dict):
                result.raw = row
        return out

    async def search_subawards(
        self,
        *,
        naics_codes: list[str] | None = None,
        awarding_agency_name: str | None = None,
        time_period_start: date | None = None,
        time_period_end: date | None = None,
        award_type_codes: list[str] | None = None,
        fields: list[str] | None = None,
        sort: str = "Sub-Award Amount",
        order: str = "desc",
        limit: int = 25,
        page: int = 1,
    ) -> SubawardSearchPage:
        """POST /search/spending_by_award/ with subawards=true (added in govdata 0.2.0).

        Returns first-tier subawards reported under prime contracts. Each row
        names both the subawardee and the prime, so callers can build the
        prime -> sub relationship.
        """
        body: dict[str, Any] = {
            "subawards": True,
            "filters": {
                "award_type_codes": list(award_type_codes or DEFAULT_AWARD_TYPE_CODES),
            },
            "fields": list(fields or DEFAULT_SUBAWARD_FIELDS),
            "limit": limit,
            "page": page,
            "sort": sort,
            "order": order,
        }
        f = body["filters"]
        if naics_codes:
            f["naics_codes"] = list(naics_codes)
        if awarding_agency_name:
            f["agencies"] = [{"type": "awarding", "tier": "toptier", "name": awarding_agency_name}]
        if time_period_start and time_period_end:
            f["time_period"] = [
                {
                    "start_date": time_period_start.isoformat(),
                    "end_date": time_period_end.isoformat(),
                }
            ]
        resp = await self._throttled_post("/search/spending_by_award/", json=body)
        return SubawardSearchPage.model_validate(resp.json())

    async def search_recipient(
        self,
        *,
        keyword: str,
        order: str = "desc",
        sort: str = "amount",
        limit: int = 5,
        page: int = 1,
    ) -> RecipientSearchPage:
        body = {
            "keyword": keyword,
            "order": order,
            "sort": sort,
            "limit": limit,
            "page": page,
        }
        resp = await self._throttled_post("/recipient/", json=body)
        return RecipientSearchPage.model_validate(resp.json())

    async def get_award_competition(self, generated_internal_id: str) -> AwardCompetition:
        """How one award was competed: offers received, extent competed, set-aside, issuing office.

        `generated_internal_id` is the `generated_internal_id` from search_awards (e.g.
        "CONT_AWD_W912J726PA018_9700_-NONE-_-NONE-")."""
        resp = await self._throttled_get(f"/awards/{generated_internal_id}/")
        return award_competition_from_detail(resp.json())

    async def get_recipient_profile(self, recipient_hash: str) -> RecipientProfile:
        """Pass the <uuid>-<level> hash from search_recipient.id, NOT the SAM UEI."""
        resp = await self._throttled_get(f"/recipient/duns/{recipient_hash}/")
        return RecipientProfile.model_validate(resp.json())
