---
navigation_title: Automerge any PR based on conditions
description: Enable Automerge for any pull request when all-files and consumer policy conditions match — parent toggle, trigger label, optional apm.yml policy, and how to prove a merge.
applies_to: {}
---

# Automerge any PR based on conditions

## Overview

Use this guide when you want Automerge to approve and merge **any** pull request whose paths and policy match your conditions — not only Dependabot-style collection bumps. Typical cases are risk-labeled human work or automation PRs outside a specific dependency collection.

What you turn on:

1. **Parent Automerge** (`obs:automerge`) on the Control Plane dashboard.
2. **All files (non-dependency)** (`obs:automerge:all-files`) — off by default.

You also need an **effective trigger label** on the PR. By default that is `oblt-aw/ai/merge-ready`. Optional consumer policy in root `apm.yml` only when you want extra labels, authors, forks, paths, weekdays, or merge-method rules.

The **control plane** only gates checkboxes. The **framework** runs validation, approval, arming, and merge. Collection meanings live in [Choose Automerge dependency collections](automerge-services.md). Checkbox mechanics live in [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md). Policy knobs live in [Configure Automerge](configure-automerge.md). For Dependabot-style bumps, start with [Automerge dependency PRs](automerge-dependency-prs.md). Prefer a **specific** dependency collection when both that collection and `all-files` match the changed paths.

Leave `all-files` off until you agree who may apply the trigger label (and any custom policy). Step-by-step journeys (customize labels, authors, forks, prove, fail-closed): [User journeys — Automerge any PR](index.md#automerge--any-pr-all-files). Production pilot enablement is tracked in [#2571](https://github.com/elastic/oblt-aw/issues/2571).

```mermaid
flowchart TD
  A[Enable obs:automerge + all-files] --> B[Optional: apm.yml automerge.policy]
  B --> C[PR opened or updated]
  C --> D{Effective trigger label present?}
  D -->|no| Z[Skip Automerge]
  D -->|yes| E{Author and fork policy pass?}
  E -->|no| Z
  E -->|yes| F[Approve / squash-merge or arm]
```

## Prerequisites

- The repository is onboarded and Automerge client triggers are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md)).
- If you add custom policy, you know your org key (for example `obs`) for the `x-oblt-aw.<org>` block in root `apm.yml` ([Define local AI assets](local-ai-assets.md)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Parent Automerge and `all-files` checkboxes | You via Control Plane dashboard |
| Optional `apm.yml` automerge policy (labels, authors, forks, paths, weekdays) | You in the consumer repository |
| Applying an effective trigger label | Maintainer, [Dependency Review](dependency-review.md), or [PR Risk Classifier](pr-risk-classifier.md) |
| Approve, merge, and deferred retry | Framework Automerge route |

## Enable condition-based Automerge

Goal: turn on parent Automerge and **All files (non-dependency)** with the default gates.

1. **Confirm Automerge clients exist** — Onboarding should have installed the pull-request and frequent-schedule Automerge triggers. If Automerge is missing from the dashboard, finish onboarding first.
2. **Optional: customize policy in root `apm.yml`** — Only if you need extra trigger labels, authors, forks, paths, or weekdays. Put them under `x-oblt-aw.<org>.workflows.automerge.policy` on the branch Automerge reads as the PR **base**. If you omit `policy`, defaults apply: `oblt-aw/ai/merge-ready` only, forks disabled, authors allow-list with control-plane bots and no consumer extras. Walkthroughs: [User journeys — Automerge any PR](index.md#automerge--any-pr-all-files). Full knobs: [Configure Automerge](configure-automerge.md).
3. **Enable the parent toggle** — On the Control Plane dashboard, check **Automerge** (`obs:automerge`).
4. **Enable All files (non-dependency)** — Check the indented **All files (non-dependency)** collection (`obs:automerge:all-files`).
5. **Wait for the next PR event** — Checkbox edits do not start Automerge by themselves. Open, label, or update a PR to exercise the path.

## Optional: trigger label from a classifier

Goal: let a shipped agent (or a maintainer) apply an effective trigger label so Automerge does not require hand-labeling every time.

1. **Pick a label path** — Default effective label is `oblt-aw/ai/merge-ready`. [PR Risk Classifier](pr-risk-classifier.md) or [Dependency Review](dependency-review.md) can apply allowlisted labels when enabled; a maintainer can apply a label by hand.
2. **Keep Automerge separate** — Parent Automerge and `all-files` must still be enabled. Labeling alone does not merge.
3. **Trust the label actor when required** — By default only the Vault app is a trusted label actor for gated labels. To allow a human or other bot, set `label-actors` in consumer policy ([Configure Automerge](configure-automerge.md); journeys: [Customize trigger labels](automerge-user-journeys.md#journey-2-customize-trigger-labels)).

## Prove a PR can Automerge

Goal: confirm approve/merge (or arm) on a real same-repo PR after enablement.

1. Open a **non-draft** same-repository PR whose changed paths fall through to `all-files` (not a more specific enabled collection you did not intend).
2. Ensure the author and fork rules pass (defaults, or your `apm.yml` policy if you set one).
3. Apply at least one **effective** trigger label (`oblt-aw/ai/merge-ready` and/or a label from `trigger-labels`).
4. Let required checks run. Automerge may squash-merge when GitHub’s merge API accepts the head, or **arm** the PR for deferred merge on the frequent schedule when checks are still pending.
5. Confirm success: approving review from Automerge, then merged or armed (bot comment with `obs-aw-automerge:armed`), not a dependency-collection skip comment.

Policy-matching **forks** stay green on `pull_request` without approve/merge (no OIDC for Vault). The frequent schedule can complete them after an effective trigger label — see [Customize forks](automerge-user-journeys.md#journey-4-customize-forks-trusted-contributor-forks).

## Fail-closed (intentional skip)

Goal: confirm Automerge does **not** approve or merge when a gate fails.

| Situation | What you should see |
|-----------|---------------------|
| Parent Automerge off, or `all-files` off for a non-dependency PR | Collection gate skip comment (`obs-aw-automerge:dependency-collection-gate`); downstream jobs do not run |
| No effective trigger label | Verify soft-skips quietly (Actions log only; no PR comment, even if author/fork would also fail); no approve/merge |
| Draft PR | Verify skips |
| Author not allowed | Verify skips |
| Untrusted fork (`forks.mode: disabled` or association mismatch) | Verify skips |

Fix the failing gate, then re-run by labeling, synchronizing, or reopening the PR. More cases (OIDC fork soft-skip, stale head): [Fail-closed journey](automerge-user-journeys.md#journey-6-fail-closed-intentional-skip).

## Outcome matrix

| Parent `obs:automerge` | `all-files` | Effective trigger label | Typical result for a non-dependency PR |
|------------------------|-------------|-------------------------|----------------------------------------|
| Off | any | any | Skip Automerge |
| On | Off | any | Collection gate skip (unless a specific enabled collection matches instead) |
| On | On | Missing | Verify skip (no approve/merge) |
| On | On | Present, checks pending | Approve, then arm / deferred merge |
| On | On | Present, merge API ready | Approve + merge (default squash; see `merge-method` in [consumer policy](automerge-services.md#consumer-policy-apmyml)) |

## Related

- [Automerge dependency PRs](automerge-dependency-prs.md) — Dependabot-style bumps with parent + collection enablement
- [Automerge routing](../routing/automerge-routing.md) — events, gates, deferred merge
- [User journeys — Automerge any PR](index.md#automerge--any-pr-all-files) — customize labels, authors, forks, and prove gates
- [Automerge user journeys](automerge-user-journeys.md) — full walkthrough page
- [Automerge workflow](../workflows/obs-aw-automerge.md) — job-level contract
- [Choose Automerge dependency collections](automerge-services.md) — collection catalogue and `apm.yml` policy schema
- [Configure Automerge](configure-automerge.md) — dashboard + all `apm.yml` policy keys
- [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md) — dashboard checkbox mechanics
