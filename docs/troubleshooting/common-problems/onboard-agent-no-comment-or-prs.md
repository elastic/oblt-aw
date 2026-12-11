---
navigation_title: Onboard agent no comment or PRs
description: The onboard-repository agent does not comment or open PRs because of missing write access, label, or token minting.
applies_to: {}
---

# Onboard agent no comment or PRs

## Symptom

You opened an onboard issue in `elastic/oblt-aw`, but there is no agent checklist comment and no `[oblt-aw][onboard]` pull requests. Or a partial run left some concerns missing.

## Cause

GitHub only applies the form label when the issue creator has push access on `elastic/oblt-aw`. Without write access, the label never sticks and `gh-aw-onboard-repository` does not start. Cross-repo PR creation also needs the agent TokenPolicy / minted token.

If the agent comments that the issue body was filtered by integrity policy, the run used a lock still on `min-integrity: approved` (DIFC tags human onboard issues as `none:public`). The override is `tools.github.min-integrity: none` on each thin lock (`gh-aw-onboard-repository-docs|obs|security.md`); after it merges, re-apply the onboard label to retry.

## Fix

1. Confirm you have **write** (or higher) on `elastic/oblt-aw` and that the issue has label `oblt-aw/onboard/repository`.

   ```bash
   gh issue view <n> --repo elastic/oblt-aw --json labels --jq '.labels[].name'
   ```

2. Check the Actions run for `onboard-repository-route` and the org lock
   (`gh-aw-onboard-repository-docs`, `-obs`, or `-security`). Detail:
   [gh-aw-onboard-repository](../../workflows/gh-aw-onboard-repository.md).

   ```bash
   gh run list --repo elastic/oblt-aw --workflow onboard-repository-route.yml --limit 5
   gh run list --repo elastic/oblt-aw --workflow gh-aw-onboard-repository-obs.lock.yml --limit 5
   ```

3. **Retry after a partial run** — For Phase 1, remove and re-apply `oblt-aw/onboard/repository` (or leave Phase 1 checked and re-apply the label). For Phase 2, ensure the Phase 1 catalog-info PR is **merged**; `onboard-phase2-ready` should check Phase 2 (or check **Phase 2 — Remaining PRs** yourself). The agent does not open duplicates for concerns that already have an open `[oblt-aw][onboard]` PR; it gap-fills missing concerns for the active phase and comments with PR URLs when that phase is complete.

4. **Phase 2 was unchecked by the workflow** — Phase 2 ran before required TokenPolicy selectors were on catalog-info `main`, the Phase 1 catalog PR was still open, or Vault could not yet mint access to the consumer. Read the abort comment, wait for vault-realizer, then check Phase 2 again.

5. **Catalog merged but Phase 2 never started** — Confirm the issue has (or had) `oblt-aw/onboard/awaiting-catalog` after Phase 1, and that the **Phase 1** TokenPolicy selectors for the consumer are on catalog-info `main`. Auto-start also needs the separate poller TokenPolicy (`token-policy-19f8047929ad`) realized so `onboard-phase2-ready` can mint — that policy is platform infra, not part of Phase 1. Check Phase 2 manually as a fallback. Label `oblt-aw/onboard/hold` pauses auto-start.

   :::{image} ../../images/onboard-repository-issue-form.png
   :alt: Onboard a repository issue form that applies label oblt-aw/onboard/repository
   :screenshot:
   :::

## See also

- [Onboard a repository](../../user-guide/onboard-a-repository.md)
- [Troubleshoot an error](../troubleshoot-an-error.md)
