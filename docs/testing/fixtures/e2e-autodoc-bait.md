# E2E autodoc bait (intentional incomplete page)

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Status

Incomplete on purpose. Do **not** treat this as finished product documentation.

## Purpose of this fixture

The live autodoc E2E harness uses this checked-in page as a deterministic, framework-owned docs gap so the audit stage can prove issue creation and the fix stage can prove PR creation without mutating default-branch source files at runtime.

## How E2E mode evaluates this file

In live E2E runs, `e2e-autodoc.yml` dispatches framework-only `e2e-trigger-obs-aw-schedule.yml` with `e2e-autodoc-mode=true`. That mode injects `E2E_AUTODOC_MODE=true` so docs-patrol evaluates only this fixture path and correlates findings with `E2E_AUTODOC_BAIT_MARKER`.

## Cleanup expectations

After validation, cleanup closes the generated autodoc issue and any linked fix PRs. This fixture file remains on the default branch so later E2E runs can exercise the same path again.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
