# E2E autodoc bait fixture

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the **live E2E fixture** for `obs:autodoc`.

## Purpose

This fixture gives docs-patrol a controlled, repository-local documentation target during live E2E runs. It is intentionally scoped to the harness and is not product documentation.

## Evaluation flow (`e2e-trigger-obs-aw-schedule.yml` + `e2e-autodoc-mode`)

1. `e2e-autodoc.yml` dispatches framework-only `.github/workflows/e2e-trigger-obs-aw-schedule.yml`.
2. The dispatch sets `e2e-autodoc-mode=true`.
3. `obs-aw-autodoc` forwards fixed audit-only instructions (`E2E_AUTODOC_MODE=true`) so docs-patrol evaluates **only** `docs/testing/fixtures/e2e-autodoc-bait.md`.
4. The audit stage opens an issue that cites this path and `E2E_AUTODOC_BAIT_MARKER`; the fix stage may open a docs PR for this fixture.

## Cleanup expectations

- Cleanup closes the E2E-created issue and any PR opened from that issue.
- The cleanup step does **not** remove this fixture from the default branch.
- Harness validation records that this fixture is still present on the default branch after cleanup.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
