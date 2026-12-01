# mactech-govdata

Shared, tested async clients for U.S. government data, used by CaptureOS and Peregrine.

| Module | Source | Auth |
|---|---|---|
| `mactech_govdata.sam_gov` | SAM.gov Opportunities v2, Entity v3, Exclusions, interested vendors, links | SAM public API key (caller supplies) |
| `mactech_govdata.usaspending` | USAspending.gov v2: awards, subawards, recipients | none |
| `mactech_govdata.sec_edgar` | SEC EDGAR | none (User-Agent required) |

**Scope:** government data clients only. No AI, persistence, or app logic. AI infrastructure belongs in a separate package.

## Versioning
SemVer. Removing or renaming any name in `tests/test_public_api_contract.py` is a major-version change. Consumers pin an exact git tag:

```toml
mactech-govdata = { git = "https://github.com/MacTech-Solutions-LLC/mactech-govdata", tag = "v0.2.0" }
```

## Dev
```
uv sync && uv run pytest            # offline tests
uv run pytest -m live               # hits real public APIs
uv run ruff check . && uv run mypy src
```
