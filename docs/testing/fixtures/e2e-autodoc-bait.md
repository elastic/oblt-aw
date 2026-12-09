# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose

The fixture gives docs-patrol a stable, checked-in target that the live autodoc E2E harness can evaluate without creating or deleting files on the default branch.

## E2E mode behavior

Framework-only `.github/workflows/e2e-trigger-obs-aw-schedule.yml` can dispatch with `e2e-autodoc-mode=true`.
In that mode, the wrapper forwards fixed audit instructions (`E2E_AUTODOC_MODE=true`) so docs-patrol evaluates this fixture path in E2E-only scope.

## Cleanup expectations

When the live E2E case creates an autodoc issue or fix PR, cleanup closes those artifacts after validation.
The fixture itself remains on the default branch unchanged; cleanup verifies this by asserting the bait file is still present.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md) and [autodoc-e2e](../autodoc-e2e.md).
