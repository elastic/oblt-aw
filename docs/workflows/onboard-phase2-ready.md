# Workflow: `onboard-phase2-ready`

## Overview

Workflow in `elastic/oblt-aw` that starts onboard **Phase 2** for issues
**armed** after Phase 1 opens the catalog-info PR. Arming applies label
`oblt-aw/onboard/awaiting-catalog` and may dispatch
`oblt-aw-onboard-watch-catalog`. This workflow only evaluates those armed
issues. When the Phase 1 catalog-info PR is **merged** and Phase 1
TokenPolicy selectors for that consumer are on `elastic/catalog-info`
default branch, it checks Phase 2 and wakes onboard.

Source: [`.github/workflows/onboard-phase2-ready.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/onboard-phase2-ready.yml)

The poller checks that the Phase 1 PR is merged **and** that git on
catalog-info `main` lists the consumer on the onboard-agent TokenPolicy
plus org-scoped sync / distribute / settings allowlists. The onboard host
then remints the **onboard agent** TokenPolicy and probes consumer access
before opening remaining PRs (including consumer CODEOWNERS / Renovate).

The poller’s own TokenPolicy (`token-policy-19f8047929ad`) is separate platform
infrastructure so this schedule can mint. It is **not** the policy Phase 2
readiness validates.

## Prerequisites

- Platform TokenPolicy `token-policy-19f8047929ad` merged into
  [`elastic/catalog-info`](https://github.com/elastic/catalog-info) and realized
  (`resources/github-token-policies/token-policy-oblt-aw-onboard-phase2-ready.yaml`;
  id in
  [`config/onboard-phase2-ready.json`](https://github.com/elastic/oblt-aw/blob/main/config/onboard-phase2-ready.json)).
  Not installed by onboard Phase 1. Required `additional_permissions` on that
  policy: `contents: write`, `issues: write`, and `pull_requests: read` (the
  poller lists `elastic/catalog-info` pulls to confirm the Phase 1 PR is
  merged). HTTP 401/403 from those API calls fail the workflow (do not soft-skip).
- Repository label `oblt-aw/onboard/awaiting-catalog` (create once if missing).
- Onboard issues armed after Phase 1 opens the catalog-info PR.

## Usage

Triggers:

- `repository_dispatch` type `oblt-aw-onboard-watch-catalog` (from Phase 1 arming)
- `schedule` about every 30 minutes (continuation for armed issues only)
- `workflow_dispatch` with optional `dry-run` and `issue-number`

For each open issue labeled `oblt-aw/onboard/awaiting-catalog` (and
`oblt-aw/onboard/repository`; skip `oblt-aw/onboard/hold`):

1. Parse Repository and Organization key; skip if Phase 2 is already checked
   (and remove the awaiting label).
2. Require full **Phase 1** selectors on catalog-info `main`
   (`onboard_phase1_catalog_ready`: onboard-agent + sync / distribute / settings).
3. Require the Phase 1 catalog-info PR for that issue to be **merged**
   (exact `Related issue` link; still-open matching PR blocks auto-start).
4. Check **Phase 2**, comment, `repository_dispatch` type
   `oblt-aw-onboard-docs`, `oblt-aw-onboard-obs`, or `oblt-aw-onboard-security`
   (from the issue org-key), and remove `awaiting-catalog`.
5. The matching `gh-aw-onboard-repository-<suffix>` lock runs Phase 2 (Vault
   poll of that org’s onboard-agent mint against the consumer, then remaining
   PRs). If the host aborts (Vault not ready), it re-arms `awaiting-catalog` so
   the next schedule can retry.

Manual Phase 2 check remains a fallback.

## Hold

Add label `oblt-aw/onboard/hold` to pause auto-start for an issue.
