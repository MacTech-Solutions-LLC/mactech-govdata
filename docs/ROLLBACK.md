# Rollback procedure

## A consumer (CaptureOS or Peregrine) breaks after a govdata upgrade
1. Revert the consumer's pin to the previous tag in `pyproject.toml` and run `uv lock`, then deploy. This takes minutes and needs no govdata change.
2. If the regression is in govdata, tag a patch release that reverts the change. Never move or delete a published tag.

## CaptureOS needs to drop govdata entirely
The CaptureOS extraction PR keeps `mactech_integrations.{sam_gov,usaspending,sec_edgar}` as thin re-export shims. To roll back:
1. `git revert <extraction merge commit>` in CaptureOS. This restores the vendored modules and removes the dependency.
2. `uv lock && uv run pytest`, then deploy as usual.

No database migrations are involved, so no data rollback is needed.
