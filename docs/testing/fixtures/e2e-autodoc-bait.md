# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose of the live autodoc E2E harness

The harness validates that docs-patrol can detect a concrete, reproducible documentation gap and open a targeted issue for that gap. This checked-in fixture provides that stable gap without requiring runtime mutation of the default branch.

## How framework-only schedule trigger evaluation works

Live E2E runs dispatch framework-only [`.github/workflows/e2e-trigger-obs-aw-schedule.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-trigger-obs-aw-schedule.yml) with `e2e-autodoc-mode=true`.

When `e2e-autodoc-mode` is enabled, the schedule wrapper forwards fixed audit instructions (`E2E_AUTODOC_MODE=true`) so docs-patrol evaluates only `docs/testing/fixtures/e2e-autodoc-bait.md`, cites this path, and includes `E2E_AUTODOC_BAIT_MARKER` in the resulting issue body.

## Cleanup expectations

After validation, automation should close the E2E-created audit issue and close any fix PR opened from that issue without merging. This fixture remains on the default branch so future live E2E runs continue to validate the same detection path.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
