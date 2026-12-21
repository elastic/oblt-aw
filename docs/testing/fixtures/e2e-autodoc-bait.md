# E2E autodoc bait fixture (intentional incomplete page)

<!-- E2E_AUTODOC_BAIT_MARKER -->

This page is the checked-in **live E2E fixture** for `obs:autodoc`.

## Fixture status

This page intentionally stays incomplete in product-doc terms so live E2E can verify that docs-patrol detects and files a drift issue for a known fixture path.

## Purpose

The autodoc live harness needs a deterministic, repository-owned document path that docs-patrol can target without creating or deleting files on the default branch at runtime. This fixture provides that stable path and marker for issue correlation.

## E2E-mode evaluation path

Framework-only `.github/workflows/e2e-trigger-obs-aw-schedule.yml` accepts `e2e-autodoc-mode=true` and forwards it into `obs-aw-autodoc.yml`. In that mode, the wrapper injects fixed audit instructions (`E2E_AUTODOC_MODE=true`) so docs-patrol evaluates only `docs/testing/fixtures/e2e-autodoc-bait.md` and files one correlated audit issue that cites this path and `E2E_AUTODOC_BAIT_MARKER`.

## Cleanup expectations

For live E2E runs, cleanup closes only the correlated audit issue and any fix PRs that reference that issue. This fixture remains on the default branch by design so later E2E runs can verify the same stable bait path and marker with exact content matching.

See [autodoc-e2e-bait](../autodoc-e2e-bait.md).
