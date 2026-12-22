# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose

The autodoc live harness needs a deterministic, checked-in documentation gap that can be audited without mutating `main` at runtime. This file is that gap: docs-patrol can report it, and the fix stage can propose a PR from it, while the fixture itself stays on the default branch for future runs.

## Framework-only E2E trigger path

The live harness dispatches framework-only [`.github/workflows/e2e-trigger-obs-aw-schedule.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-trigger-obs-aw-schedule.yml) with `e2e-autodoc-mode=true`.

That route forwards E2E mode to autodoc so docs-patrol receives fixed E2E instructions (`E2E_AUTODOC_MODE=true`) and evaluates only this fixture path. The resulting audit issue must cite both this file path and `E2E_AUTODOC_BAIT_MARKER`.

## Cleanup expectations

- The audit issue opened for this bait fixture is closed during harness cleanup.
- Any fix PR opened from that issue is also closed during cleanup (without merge).
- This fixture file remains present on the default branch after cleanup.

Normal production schedule/client runs do not use this fixture as a product documentation source.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
