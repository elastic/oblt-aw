# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc` and is intentionally kept incomplete for the harness.

## Purpose

Use this checked-in fixture to verify that docs-patrol can detect a known documentation gap and open a correlated issue for this exact path in live E2E runs.

## Framework-only E2E wiring

- `e2e-autodoc.yml` dispatches framework-only `e2e-trigger-obs-aw-schedule.yml` with `e2e-autodoc-mode=true`.
- The wrapper passes `E2E_AUTODOC_MODE=true` in platform additional instructions so docs-patrol evaluates only this fixture path.
- Client `trigger-obs-aw-schedule-daily.yml` remains unchanged for production schedule runs.

## Cleanup expectations

- Live E2E cleanup closes the issue and any fix PR opened from the issue.
- This fixture file remains on the default branch as a stable bait target for future runs.

## Intentional gap for live E2E

This fixture intentionally omits full end-user documentation (for example complete usage/runbook detail) so E2E autodoc mode can continue to assert a detectable docs gap at this path.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
