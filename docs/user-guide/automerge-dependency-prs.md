---
navigation_title: Automerge dependency PRs
description: Enable Automerge for Dependabot-style dependency bumps — parent toggle, matching collection, optional Dependency Review for merge-ready, and how to prove a merge.
applies_to: {}
---

# Automerge dependency PRs

## Overview

Use this guide when you want Automerge to approve and squash-merge **bot dependency pull requests** (Dependabot, Renovate, Updatecli, and similar allow-listed authors) for the file collections you trust.

What you turn on:

1. **Parent Automerge** (`obs:automerge`) on the Control Plane dashboard.
2. **One or more dependency collection checkboxes** that match the files those bots change (for example GitHub Actions bumps or Python lockfiles).

Optional: enable **Dependency Review** so the agent can apply the `oblt-aw/ai/merge-ready` trigger label when risk gates pass. Dependency Review does not merge; Automerge does.

The **control plane** only gates checkboxes. The **framework** runs validation, approval, arming, and merge. Collection meanings live in [Choose Automerge dependency collections](automerge-services.md). Checkbox mechanics live in [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md). For non-dependency PRs (labels, authors, forks, paths), use [Automerge any PR based on conditions](automerge-any-pr.md).

Step-by-step walkthroughs: [Automerge user journeys — Dependency PRs](automerge-user-journeys.md#dependency-prs) (also listed under [User journeys](index.md#user-journeys)).

```mermaid
flowchart TD
  A[Enable obs:automerge + matching collection] --> B[Optional: enable Dependency Review]
  B --> C[Allowed bot opens or updates a dependency PR]
  C --> D{Effective trigger label present?}
  D -->|no| Z[Skip Automerge]
  D -->|yes| E{Parent and collection enabled?}
  E -->|no| Z
  E -->|yes| F[Approve / squash-merge or arm]
```

## Prerequisites

- The repository is onboarded and Automerge client triggers are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md)).
- You know which dependency collection matches the bots you care about ([Choose Automerge dependency collections](automerge-services.md)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Parent Automerge and collection checkboxes | You via Control Plane dashboard |
| Optional Dependency Review checkbox | You via Control Plane dashboard |
| Applying `oblt-aw/ai/merge-ready` (or another effective trigger label) | Dependency Review, a maintainer, or a repo classifier / bridge |
| Approve, merge, and deferred retry | Framework Automerge route |

## Enable dependency Automerge

Goal: turn on parent Automerge and the collection that matches your bot bumps.

1. **Confirm Automerge clients exist** — Onboarding should have installed the pull-request and frequent-schedule Automerge triggers. If Automerge is missing from the dashboard, finish onboarding first.
2. **Pick the collection** — Read the catalogue and enable only what you trust (for example `github-actions` for workflow pin bumps, `python` for lockfiles). Prefer a specific collection over **All files (non-dependency)**.
3. **Enable the parent toggle** — On the Control Plane dashboard, check **Automerge** (`obs:automerge`).
4. **Enable the matching collection** — Check the indented collection under Automerge (for example `obs:automerge:github-actions`).
5. **Wait for the next PR event** — Checkbox edits do not start Automerge by themselves. A matching bot PR (`opened`, `synchronize`, `reopened`, or `labeled`) exercises the path.

## Optional: Dependency Review for merge-ready

Goal: let Dependency Review apply `oblt-aw/ai/merge-ready` on low-to-moderate risk bot PRs so Automerge has an effective trigger label without hand-labeling.

1. **Enable Dependency Review** — Check **Dependency Review** (`obs:dependency-review`) on the Control Plane dashboard. Full steps: [Get Dependency Review on pull requests](dependency-review.md).
2. **Keep Automerge separate** — Parent Automerge and the matching collection must still be enabled. Dependency Review can label a PR even when Automerge is off; labeling alone does not merge.
3. **Expect the default label** — `oblt-aw/ai/merge-ready` is always an effective Automerge trigger. You do not need custom `apm.yml` policy for the common bot path.

## Prove a dependency PR can Automerge

Goal: confirm approve/merge (or arm) on a real bot PR after enablement.

1. Wait for an **allow-listed bot** dependency PR whose changed paths match an **enabled** collection (see the catalogue).
2. Confirm an **effective trigger label** is on the PR (`oblt-aw/ai/merge-ready` from Dependency Review or a maintainer, unless you added other labels in consumer policy).
3. Let required checks run. Automerge may squash-merge when GitHub’s merge API accepts the head, or **arm** the PR for deferred merge on the frequent schedule when checks are still pending.
4. Confirm success: approving review from Automerge, then merged or armed (bot comment with `obs-aw-automerge:armed`), not a dependency-collection skip comment.

## Fail-closed (intentional skip)

Goal: confirm Automerge does **not** approve or merge when a gate fails.

| Situation | What you should see |
|-----------|---------------------|
| Parent Automerge off | Skip Automerge |
| Matching collection off (paths classify to that collection) | Collection gate skip comment (`obs-aw-automerge:dependency-collection-gate`); downstream jobs do not run |
| No effective trigger label | Verify soft-skips quietly (Actions log only; no PR comment, even if author/fork would also fail); no approve/merge |
| Draft PR | Verify skips |
| Author not allowed (not a control-plane bot / policy deny) | Verify skips |

Fix the failing gate, then re-run by labeling, synchronizing, or reopening the PR. Full walkthrough: [Fail-closed dependency skips](automerge-user-journeys.md#fail-closed-dependency-skips).

## Outcome matrix

| Parent `obs:automerge` | Matching collection | Effective trigger label | Typical result for a dependency bot PR |
|------------------------|---------------------|-------------------------|----------------------------------------|
| Off | any | any | Skip Automerge |
| On | Off for that classification | any | Collection gate skip |
| On | On | Missing | Verify skip (no approve/merge) |
| On | On | Present, checks pending | Approve, then arm / deferred merge |
| On | On | Present, merge API ready | Approve + squash-merge |

## Related

- [Automerge any PR based on conditions](automerge-any-pr.md) — `all-files` plus labels, authors, forks, paths
- [Automerge routing](../routing/automerge-routing.md) — events, gates, deferred merge
- [Automerge user journeys](automerge-user-journeys.md) — dependency and all-files walkthroughs
- [Automerge workflow](../workflows/obs-aw-automerge.md) — job-level contract
- [Choose Automerge dependency collections](automerge-services.md) — collection catalogue and `apm.yml` policy schema
- [Get Dependency Review on pull requests](dependency-review.md) — analysis comment and merge-ready label
- [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md) — dashboard checkbox mechanics
- [User journeys](index.md#user-journeys) — catalog grouped by feature
