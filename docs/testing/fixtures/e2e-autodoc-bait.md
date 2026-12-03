# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose

The live autodoc E2E harness needs a stable, known docs target that can be audited without depending on recent production documentation drift. This fixture provides that deterministic target so the harness can verify issue creation, remediation flow, and evidence matching.

## How E2E mode evaluates this file

Framework-only `e2e-trigger-obs-aw-schedule.yml` can dispatch schedule orchestration with `e2e-autodoc-mode=true`. In that mode, the wrapper injects `E2E_AUTODOC_MODE=true`, and docs-patrol evaluates this fixture path as the bounded audit target rather than normal schedule lookback-driven drift.

## Cleanup expectations

When the live E2E run completes, cleanup closes the issue and any generated remediation PR instead of merging changes. This fixture file remains checked in on the default branch as the long-lived E2E target.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
