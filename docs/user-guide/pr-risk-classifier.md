---
navigation_title: Get a risk classification for any PR
description: Enable PR Risk Classifier to comment a structured risk verdict on allow-listed pull requests and optionally apply an Automerge trigger label.
applies_to: {}
---

# Get a risk classification for any PR

## Overview

**PR Risk Classifier** (`obs:pr-risk-classifier`) classifies risk on allow-listed pull requests in your repository. On each matching PR it can:

1. Post a **verdict comment** with a short human summary and a machine-readable `low` / `medium` / `high` block.
2. Optionally apply **one allowlisted Automerge trigger label** when policy mode is `apply-label`, the verdict is at or below `max-risk-for-label`, and the hard gates pass.

You enable it from the Control Plane dashboard. The **framework** owns the route, agent lock, and label reconcile rules. The **control plane** only gates whether it runs for your repository.

PR Risk Classifier does **not** approve or merge. Automerge is a separate enablement. Maturity is **experimental** and `default_enabled` is **false**. Policy how-to: [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md). Condition-based Automerge that can consume a trigger label: [Automerge any PR based on conditions](automerge-user-journeys.md).

```mermaid
flowchart TD
  A[Enable obs:pr-risk-classifier on Control Plane dashboard] --> B[Author opens or updates a PR]
  B --> C{Prelude allows pr-risk-classifier?}
  C -->|no| Z[Skip]
  C -->|yes| AA{Author and fork policy ok?}
  AA -->|no| Z
  AA -->|yes| D{Risk-level Markdown on PR base?}
  D -->|no| E[Skip model; comment risk high; no label]
  D -->|yes| F[Agent classifies against your definitions]
  F --> G[Verdict comment on the PR]
  G --> H{mode apply-label and risk at or below max-risk-for-label?}
  H -->|yes| I[Apply one allowlisted Automerge trigger label]
  H -->|no| J[No trigger label]
  I --> K[Optional: Automerge if parent and collection enabled]
```

## Prerequisites

- The repository is registered and Observability pull-request clients are installed (`trigger-obs-aw-pull-request.yml`). See [Onboard a repository](onboard-a-repository.md).
- **PR Risk Classifier** (`obs:pr-risk-classifier`) is checked on the Control Plane dashboard. See [Enable or disable an agentic workflow](enable-a-new-workflow.md).
- Root `apm.yml` on the PR **base** defines what `low`, `medium`, and `high` mean for this repository (Markdown via `additional-instructions` or fragments). Without that Markdown, an enabled run fail-closes to **high** and never labels. See [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md).

## Enable PR Risk Classifier

1. Commit risk-level Markdown and optional policy under `x-oblt-aw.<org>.workflows.pr-risk-classifier` on the branch that will be the PR **base** (usually the default branch). Details: [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md).
2. Open the Control Plane dashboard issue (`label:oblt-aw/dashboard`).
3. Check **PR Risk Classifier** (`obs:pr-risk-classifier`). GitHub saves on click.
4. Wait for the next matching PR (`opened`, new commits, or reopen). Checking the box does not run the agent by itself.

Start with `mode: comment-only` (the default when unset) so you only get comments. Keep `trigger-labels` empty during that pilot: every label in that allowlist is removed before each classify run (and on fail-closed), no matter who applied it. Switch to `apply-label` with dedicated classifier labels after the verdicts look right.

## When it runs

PR Risk Classifier runs when **all** of these are true:

| Condition | Detail |
|-----------|--------|
| Event | `pull_request` with action `opened`, `synchronize`, or `reopened` |
| Gate | Control Plane dashboard has `obs:pr-risk-classifier` enabled (`enabled-workflows` includes that id) |
| Author | Control-plane bots in [`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) always pass. Consumer `policy.authors.allow-list` appends human (or other) logins. `author-association` mode is also supported |
| Fork | Default `policy.forks.mode: disabled` (same-repo only). Optional `author-association` for forks |
| Precedence with Dependency Review | If `obs:dependency-review` is enabled and the PR author is in the control-plane allow list, the pull-request event orchestrator skips PR Risk Classifier so Dependency Review is the single risk-comment path. Same-repo `e2e:pr-risk-classifier` and `e2e:pr-risk-classifier-low` fixtures are exempt. |

Author and fork checks run in the wrapper `decide` job (quiet soft-skip when they fail). Same-repo E2E fixture branches for other workflows (for example ESTC, PR Actions Detective, Dependency Review fixtures) skip this route by design. For the matching Dependency Review-side explanation, see [Get Dependency Review on pull requests](dependency-review.md#when-it-runs).

Nested agent activation is separate from wrapper `authz-ok`. The GH-AW lock only activates for repository write/maintainer/admin roles or the static control-plane `on.bots` list (synced from `allowed_pr_authors.json`). Putting a GitHub App in consumer `authors.allow-list` alone can pass decide and still soft-skip the agent — add that app to the control-plane allow list when it must run the classifier.

Client chain: `trigger-obs-aw-pull-request.yml` → `obs-aw-event-pull-request.yml` → `obs-aw-pr-risk-classifier.yml`.

Policy and risk-level Markdown resolve from the PR **base** SHA (same trust model as Automerge and Dependency Review), never from the PR head.

## What you see on the PR

### Verdict comment

The agent (or the fail-closed control-plane path) posts a comment with a short summary and a fenced verdict block:

```text
---pr-risk-classifier:verdict---
risk: <low|medium|high>
label_eligible: <true|false>
reasons:
- <short reason>
---/pr-risk-classifier:verdict---
```

Only `low`, `medium`, and `high` are valid. Unknown values become **high**. The comment includes the workflow run URL so you can open the Actions run that produced the verdict.

### Fail-closed when risk definitions are missing

If the workflow is enabled but resolve finds **no** consumer risk-level Markdown on the PR base:

- The model job is **skipped**
- A comment is posted with verdict **high** and `label_eligible: false` (marker `obs-aw-pr-risk-classifier:highest-default`)
- No Automerge trigger label is applied
- Every label listed in `trigger-labels` that is present on the PR is removed (regardless of who applied it)

### Automerge trigger label

Labels are applied only by the wrapper after deterministic checks — not by free-form agent label inventing. Requirements:

| Requirement | Detail |
|-------------|--------|
| Mode | `policy.mode` is `apply-label` (default `comment-only` never labels) |
| Ceiling | Verdict risk is at or below `max-risk-for-label` (default `low`) |
| Allowlist | `trigger-labels` is non-empty; empty means never label |
| Hard gates | Draft PRs, missing diff/context, or missing risk definitions force **high** and `label_eligible: false` |

`label_eligible: false` in the verdict can also mean shadow mode (`comment-only`) or an empty allowlist, even when the assessed risk band is low. Configure mode, ceiling, labels, authors, and forks in [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md).

## How it works with Automerge

| Piece | Role |
|-------|------|
| PR Risk Classifier | Comments a verdict and may apply one allowlisted trigger label |
| Automerge parent (`obs:automerge`) | Turns Automerge on for the repository |
| Collection (often `obs:automerge:all-files`) | Allows non-dependency paths to proceed when policy matches |

List the same trigger label under Automerge `trigger-labels`. If you set Automerge `label-actors.allow`, put **actor logins** there (for example `elastic-vault-github-plugin-prod[bot]`), not label names — a label string in that list does not authorize the publisher. Classifier labeling alone does not merge. How-to: [Automerge any PR based on conditions](automerge-user-journeys.md). Automerge policy: [Configure Automerge](configure-automerge.md).

## Troubleshooting

| Symptom | What to check |
|---------|----------------|
| No PR Risk Classifier job | Dashboard checkbox off, repo not onboarded, or PR author not on the allow list — [Workflows skipped or not running](../troubleshooting/common-problems/workflows-skipped-or-not-running.md) |
| Job soft-skipped for author or fork | Decide failed author/fork policy (not a control-plane bot and not allowed by consumer `authors` / `forks`) — [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md) |
| Verdict always `high` with highest-default marker | Risk-level Markdown missing on the PR base; add fragments or inline instructions — [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md) |
| Comment present but no trigger label | `mode` is still `comment-only`, `trigger-labels` empty, risk above `max-risk-for-label`, or a hard gate (draft, missing diff). See [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md) |
| Trigger label present but PR not merged | Enable Automerge parent + matching collection; list the label in Automerge policy; PR Risk Classifier does not merge |

## References

- Configure policy and local assets: [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md)
- Workflow wrapper: [obs-aw-pr-risk-classifier](../workflows/obs-aw-pr-risk-classifier.md)
- Local AI assets: [Define local AI assets](local-ai-assets.md)
- Automerge condition-based how-to: [Automerge any PR based on conditions](automerge-user-journeys.md)
- Automerge policy: [Configure Automerge](configure-automerge.md)
- Catalog entry: [Agentic workflow catalog by outcome](../knowledge-base/agentic-workflows/by-outcome.md)
- Sibling bot dependency review: [Get Dependency Review on pull requests](dependency-review.md)
