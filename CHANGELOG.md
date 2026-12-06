# Changelog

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
