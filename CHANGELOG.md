# Changelog

## 0.8.0 — 2026-12-19
- Added `UsaSpendingClient.get_award_competition(generated_internal_id)` returning `AwardCompetition`: FPDS offers received, extent competed, set-aside, solicitation procedures, NAICS/PSC, and the issuing office (PIID prefix plus USAspending's office name). Offers received stays `None` when the record leaves it blank. It is additive.

## 0.7.0 — 2026-12-07
- Added an optional keyword `place_of_performance_states` filter to `UsaSpendingClient.search_awards()` (U.S. state codes; sent as USAspending's `place_of_performance_locations`). It is additive, and the default leaves old behavior unchanged.

## 0.6.0 — 2026-12-07
- `AwardSearchResult` now carries `base_obligation_date`, `last_modified_date` and `recipient_location`. These fields were requested, but the model dropped them, so callers got awards with no date or location.
- `search_awards()` sets each result's `raw` to the row as returned, which is what the field's comment already said it did. It is additive.

## 0.5.0 — 2026-12-05
- Added an optional keyword `set_aside_type_codes` filter to `UsaSpendingClient.search_awards()` (FPDS set-aside codes such as `SDVOSBC`, `SDVOSBS`). It is additive, and the default leaves old behavior unchanged.

## 0.3.1 — 2026-12-01
- Ship the `py.typed` marker so consumers type-check against the package (PEP 561).

## 0.3.0 — 2026-12-01
- Added an optional keyword `keywords` filter to `UsaSpendingClient.search_awards()`. It is additive, and the default leaves old behavior unchanged.

## 0.2.0 — 2026-12-01
- Added `UsaSpendingClient.search_subawards()` with `SubawardSearchPage` / `SubawardSearchResult`.
- Added an optional keyword `date_type` to `UsaSpendingClient.search_awards()`. The default is `None`, which leaves the old behavior unchanged.

## 0.1.0 (baseline, not tagged separately)
- Copied out of CaptureOS `packages/integrations` (origin/main `72d4263`) with no behavior changes: `sam_gov/`, `usaspending/`, `sec_edgar/` and their tests. The only edit was renaming the package `mactech_integrations` to `mactech_govdata`.
