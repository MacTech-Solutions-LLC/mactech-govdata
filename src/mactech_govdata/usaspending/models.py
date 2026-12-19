"""Pydantic models for USASpending.gov API responses.

We model only the fields MacTech consumes; everything else stays in the
raw_payload column. Loose config (extra=ignore) keeps us forward-compatible
when USASpending adds fields. Do NOT add `from __future__ import annotations`
here — pydantic v2 needs runtime-resolvable annotations.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class PageMetadata(_Loose):
    page: int = 1
    has_next: bool = Field(default=False, alias="hasNext")
    has_previous: bool = Field(default=False, alias="hasPrevious")
    last_record_unique_id: int | None = None
    last_record_sort_value: str | None = None
    next: int | None = None
    previous: int | None = None
    count: int | None = None


class AwardSearchResult(_Loose):
    """One row from POST /api/v2/search/spending_by_award/."""

    internal_id: int | None = None
    generated_internal_id: str | None = None
    award_id_field: str | None = Field(default=None, alias="Award ID")
    recipient_name: str | None = Field(default=None, alias="Recipient Name")
    recipient_uei: str | None = Field(default=None, alias="Recipient UEI")
    award_amount: Decimal | None = Field(default=None, alias="Award Amount")
    description: str | None = Field(default=None, alias="Description")
    awarding_agency: str | None = Field(default=None, alias="Awarding Agency")
    awarding_subagency: str | None = Field(default=None, alias="Awarding Sub Agency")
    contract_award_type: str | None = Field(default=None, alias="Contract Award Type")
    period_of_performance_start_date: date | None = Field(
        default=None, alias="Period of Performance Start Date"
    )
    period_of_performance_current_end_date: date | None = Field(
        default=None, alias="Period of Performance Current End Date"
    )
    # Contract-award field names for the same dates (request "Start Date"/"End Date").
    start_date: date | None = Field(default=None, alias="Start Date")
    end_date: date | None = Field(default=None, alias="End Date")
    pop_state_code: str | None = Field(default=None, alias="Place of Performance State Code")
    # When the award was first obligated (the award date for a new award), and the last action on it.
    base_obligation_date: date | None = Field(default=None, alias="Base Obligation Date")
    last_modified_date: str | None = Field(default=None, alias="Last Modified Date")
    # {"city_name", "state_code", "country_name", ...} when "Recipient Location" is requested.
    recipient_location: dict[str, Any] | None = Field(default=None, alias="Recipient Location")
    # USASpending returns these as objects {"code": str, "description": str},
    # not bare strings. We don't use them in enrichment (we already have the
    # opp's naics_code), so keep them as a flexible dict.
    naics_field: dict[str, Any] | None = Field(default=None, alias="NAICS")
    psc_field: dict[str, Any] | None = Field(default=None, alias="PSC")
    raw: dict[str, Any] | None = None  # the row as returned, set by client.search_awards


class AwardSearchPage(_Loose):
    spending_level: str | None = None
    limit: int | None = None
    results: list[AwardSearchResult] = Field(default_factory=list)
    page_metadata: PageMetadata | None = None
    messages: list[str] | None = None


class SubawardSearchResult(_Loose):
    """One row from spending_by_award with subawards=true (govdata 0.2.0)."""

    internal_id: str | None = None
    prime_award_generated_internal_id: str | None = None
    subaward_id: str | None = Field(default=None, alias="Sub-Award ID")
    subawardee_name: str | None = Field(default=None, alias="Sub-Awardee Name")
    subawardee_uei: str | None = Field(default=None, alias="Sub-Recipient UEI")
    subaward_date: date | None = Field(default=None, alias="Sub-Award Date")
    subaward_amount: Decimal | None = Field(default=None, alias="Sub-Award Amount")
    description: str | None = Field(default=None, alias="Sub-Award Description")
    subawardee_location: dict[str, Any] | None = Field(default=None, alias="Sub-Recipient Location")
    prime_recipient_name: str | None = Field(default=None, alias="Prime Recipient Name")
    prime_award_id: str | None = Field(default=None, alias="Prime Award ID")
    prime_recipient_uei: str | None = Field(default=None, alias="Prime Award Recipient UEI")
    awarding_agency: str | None = Field(default=None, alias="Awarding Agency")
    awarding_subagency: str | None = Field(default=None, alias="Awarding Sub Agency")
    naics_field: dict[str, Any] | None = Field(default=None, alias="NAICS")


class SubawardSearchPage(_Loose):
    spending_level: str | None = None
    limit: int | None = None
    results: list[SubawardSearchResult] = Field(default_factory=list)
    page_metadata: PageMetadata | None = None
    messages: list[str] | None = None


class RecipientSearchHit(_Loose):
    """One result from POST /api/v2/recipient/."""

    id: str  # the <uuid>-<C|P|R> hash
    name: str | None = None
    uei: str | None = None
    duns: str | None = None
    amount: Decimal | None = None
    recipient_level: str | None = None


class RecipientSearchPage(_Loose):
    page_metadata: PageMetadata | None = None
    results: list[RecipientSearchHit] = Field(default_factory=list)


class RecipientTotals(_Loose):
    contract_amount: Decimal | None = None
    assistance_amount: Decimal | None = None
    transactions: int | None = None


class RecipientProfile(_Loose):
    """GET /api/v2/recipient/duns/<HASH>/."""

    name: str | None = None
    uei: str | None = None
    duns: str | None = None
    parent_name: str | None = None
    parent_uei: str | None = None
    recipient_level: str | None = None
    business_types: list[str] | None = None
    total_amounts: RecipientTotals | None = None
    location: dict[str, Any] | None = None


class AwardCompetition(_Loose):
    """How one contract award was competed (USAspending award detail, latest transaction's FPDS fields).

    `offers_received` is FPDS "number of offers received": None when the record leaves it blank, never guessed.
    `office_code` is the first six characters of the PIID, which for DoD and most civilian awards is the issuing
    contracting office (DoDAAC/AAC); `office_name` is USAspending's awarding office name.
    """

    generated_internal_id: str
    piid: str | None = None
    recipient_name: str | None = None
    recipient_uei: str | None = None
    amount: Decimal | None = None
    offers_received: int | None = None
    extent_competed: str | None = None
    extent_competed_description: str | None = None
    set_aside: str | None = None
    set_aside_description: str | None = None
    solicitation_procedures: str | None = None
    office_code: str | None = None
    office_name: str | None = None
    naics: str | None = None
    psc: str | None = None
    date_signed: date | None = None


def award_competition_from_detail(d: dict[str, Any]) -> AwardCompetition:
    c = d.get("latest_transaction_contract_data") or {}
    rec = d.get("recipient") or {}
    piid = d.get("piid") or None

    def _int(v: Any) -> int | None:
        try:
            return int(str(v).strip()) if v not in (None, "") else None
        except ValueError:
            return None

    naics = c.get("naics") or (d.get("naics_hierarchy") or {}).get("base_code", {}).get("code")
    psc = c.get("product_or_service_code") or (d.get("psc_hierarchy") or {}).get("base_code", {}).get("code")
    signed = d.get("date_signed")
    return AwardCompetition(
        generated_internal_id=str(d.get("generated_unique_award_id") or d.get("id") or ""),
        piid=piid, recipient_name=rec.get("recipient_name"), recipient_uei=rec.get("recipient_uei"),
        amount=d.get("total_obligation"), offers_received=_int(c.get("number_of_offers_received")),
        extent_competed=c.get("extent_competed"), extent_competed_description=c.get("extent_competed_description"),
        set_aside=c.get("type_set_aside"), set_aside_description=c.get("type_set_aside_description"),
        solicitation_procedures=c.get("solicitation_procedures"),
        office_code=piid[:6].upper() if piid and len(piid) >= 6 else None,
        office_name=(d.get("awarding_agency") or {}).get("office_agency_name"),
        naics=str(naics) if naics else None, psc=str(psc) if psc else None,
        date_signed=date.fromisoformat(signed[:10]) if isinstance(signed, str) and len(signed) >= 10 else None,
    )
