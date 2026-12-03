# E2E autodoc bait (intentional fixture page)

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Status

Incomplete on purpose. This fixture now includes the required explanatory content, but it is still intentionally **not** product documentation.

## Purpose

The fixture gives docs-patrol a stable, checked-in documentation target that live E2E can audit without mutating default-branch content at runtime.

## Framework-only E2E evaluation path

When live E2E runs, `e2e-autodoc.yml` dispatches framework-only `e2e-trigger-obs-aw-schedule.yml` with `e2e-autodoc-mode=true`. That mode injects `E2E_AUTODOC_MODE=true` so docs-patrol evaluates only this file.

## Cleanup expectations

Live E2E expects the resulting audit issue and any fix PR to be closed during cleanup. This fixture file (and `E2E_AUTODOC_BAIT_MARKER`) stays on the default branch for future deterministic E2E runs.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
