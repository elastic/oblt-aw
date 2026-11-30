# Workflow: `onboard-phase2-ready`

## Overview

Scheduled (and manual) workflow in `elastic/oblt-aw` that starts onboard
**Phase 2** when the **Phase 1** TokenPolicy selectors for that consumer are
on `elastic/catalog-info` default branch.

Source: [`.github/workflows/onboard-phase2-ready.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/onboard-phase2-ready.yml)

This is **not** a catalog-info merge bridge. Catalog merge alone does not mean
Vault has applied the Phase 1 selectors. This poller only checks **git** for
those Phase 1 selectors, then checks Phase 2 and dispatches onboard. The
onboard host then remints the **onboard agent** TokenPolicy and probes
consumer access before opening remaining PRs.

The poller’s own TokenPolicy (`token-policy-19f8047929ad`) is separate platform
infrastructure so this schedule can mint. It is **not** the policy Phase 2
readiness validates.

## Prerequisites

- Platform TokenPolicy `token-policy-19f8047929ad` merged into catalog-info and
  realized (one-off; reference YAML under
  [`platform/catalog-info/resources/github-token-policies/token-policy-oblt-aw-onboard-phase2-ready.yaml`](https://github.com/elastic/oblt-aw/blob/main/platform/catalog-info/resources/github-token-policies/token-policy-oblt-aw-onboard-phase2-ready.yaml);
  id in
  [`config/onboard-phase2-ready.json`](https://github.com/elastic/oblt-aw/blob/main/config/onboard-phase2-ready.json)).
  Not installed by onboard Phase 1.
- Open onboard issues labeled `oblt-aw/onboard/repository`.

## Usage

Triggers:

- `schedule` about every 30 minutes
- `workflow_dispatch` with optional `dry-run`

For each open onboard issue (skip `oblt-aw/onboard/hold`):

1. Parse Repository and Organization key; skip if Phase 2 is already checked.
2. Require full **Phase 1** selectors on catalog-info `main`
   (`onboard_phase1_catalog_ready`).
3. Check **Phase 2**, comment, and `repository_dispatch` type
   `oblt-aw-onboard-phase2`.
4. `gh-aw-onboard-repository` runs Phase 2 (Vault poll of the **onboard agent**
   mint, then remaining PRs).

Manual Phase 2 check remains a fallback.

## Hold

Add label `oblt-aw/onboard/hold` to pause auto-start for an issue.
