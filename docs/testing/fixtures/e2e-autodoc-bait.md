# E2E autodoc bait (intentional incomplete-doc fixture)

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose

This fixture gives docs-patrol a stable, checked-in target that intentionally looks like an incomplete docs page during live E2E, without creating or deleting default-branch content at runtime.

## How `e2e-trigger-obs-aw-schedule.yml` evaluates this file

The framework-only dispatcher [`e2e-trigger-obs-aw-schedule.yml`](../../workflows/e2e-trigger-obs-aw-schedule.md) forwards `e2e-autodoc-mode=true` to the schedule orchestrator. That E2E mode injects `E2E_AUTODOC_MODE=true`, which scopes docs-patrol to this fixture path so the audit can deterministically validate issue creation and correlation.

## Cleanup expectations

Live E2E cleanup closes the generated autodoc issue and any fix PRs tied to that issue. This fixture remains on the default branch by design so future live E2E runs can reuse the same deterministic bait path and marker.

## Status

Incomplete on purpose for E2E signal generation; complete as fixture documentation. Do **not** treat this page as end-user product documentation.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md) and [autodoc-e2e](../autodoc-e2e.md).
