# Workflow: `obs-aw-pr-risk-classifier.yml`

## Overview

Source file: [.github/workflows/obs-aw-pr-risk-classifier.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-pr-risk-classifier.yml)

Reusable wrapper that calls the Observability-owned PR Risk Classifier lock in this repository. Client `trigger-obs-aw-pull-request.yml` routes `pull_request` events here when prelude allows `obs:pr-risk-classifier`. Author and fork gates run in the wrapper `decide` job against consumer APM policy.

This route classifies PR risk, comments with a structured verdict, and optionally applies an allowlisted Automerge trigger label. It does **not** approve or merge. Automerge stays a separate workflow.

## Prerequisites

- Triggered via `workflow_call` from the pull_request event orchestrator (`obs-aw-event-pull-request.yml` ← client `trigger-obs-aw-pull-request.yml`).
- Control Plane dashboard gate for registry id `pr-risk-classifier` (`obs:pr-risk-classifier`).
- Author passes control-plane bots ([allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json)) and/or consumer `policy.authors` (see below).

## Usage

Ingress routes here when:

- `github.event_name == 'pull_request'`,
- action is `opened` / `synchronize` / `reopened`, and
- Control Plane dashboard gate passes for `obs:pr-risk-classifier`.

The event orchestrator skips this job when Dependency Review is enabled and the PR author is on the control-plane allow list ([`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json)). Dependency Review owns risk comments and `oblt-aw/ai/merge-ready` on those PRs. When Dependency Review is off, this route still runs for eligible authors. Same-repo `e2e:pr-risk-classifier` and `e2e:pr-risk-classifier-low` fixtures stay eligible so classifier E2E is not blocked by a Dependency Review dashboard gate.

Author / fork eligibility is evaluated in `decide` (not in the orchestrator `if:`). Unmatched authors soft-skip quietly (`authz-ok=false`).

Maturity is **experimental** with `default_enabled: false`.

## Consumer contract

### APM policy (actuation knobs)

Under `x-oblt-aw.<org>.workflows.pr-risk-classifier.policy` on the PR **base** revision:

| Key | Default when unset | Meaning |
| --- | --- | --- |
| `trigger-labels` | `[]` | Allowlisted Automerge trigger labels this workflow may apply |
| `mode` | `comment-only` | `comment-only` never labels; `apply-label` may label when eligible |
| `max-risk-for-label` | `low` | Highest verdict (`low` / `medium` / `high`) that may receive a label |
| `authors` | `allow-list` with no extras | Control-plane bots always pass. `allow-list` appends logins; `author-association` allows matching non-bot associations |
| `forks` | `disabled` (same-repo only) | `mode: disabled` rejects fork heads. `mode: author-association` allows forks when `author_association` is listed (for example `MEMBER` / `OWNER`) |

Wrapper `authors.allow-list` does not expand nested GH-AW `on.bots`. App actors that must run the agent belong in control-plane `allowed_pr_authors.json` (synced into the lock) or need a write/maintainer/admin role; otherwise decide may pass and the agent still soft-skips.

Keep `forks.mode: disabled` unless you have a trusted execution path. Eligible forks on plain `pull_request` usually cannot mint the OIDC token the wrapper write jobs need. Resolve sets `install-apm-packages` only for same-repo heads so fork PRs do not fail create-token before decide. A provenance-checked trusted path is not part of the default client trigger yet.

Invalid values fail resolve (fail closed). Empty `trigger-labels` means never label.

```yaml
x-oblt-aw:
  version: 1
  obs:
    common: {}
    workflows:
      pr-risk-classifier:
        policy:
          mode: comment-only
          max-risk-for-label: low
          trigger-labels:
            - nightshift:risk-low
          authors:
            mode: allow-list
            allow-list:
              - rockdaboot
          forks:
            mode: disabled
        additional-instructions-fragments:
          - pr-risk-levels
```

To arm Automerge after a label is applied, also list that label under automerge `trigger-labels` / `label-actors` as usual.

### Markdown risk-level meanings only

Consumer **Markdown** (via `additional-instructions` / `additional-instructions-fragments`) defines what `low`, `medium`, and `high` mean for this repository. Do not put labels, mode, max-risk, authors, or forks in Markdown. Resolve injects an **Effective Pr-Risk-Classifier Policy** block for actuation knobs.

### Fail-closed default when definitions are missing

When the workflow is enabled but resolve finds **no** consumer risk-level Markdown (no consumer fragments or inline instructions):

- The wrapper **skips the model**
- Posts a comment with verdict **high** and `label_eligible: false`
- Applies **no** Automerge trigger label
- Removes any previously applied allowlisted trigger labels

### Trusted resolve ref

The wrapper passes `consumer-ref` as the PR **base** SHA (same trust model as automerge and dependency-review). Do not resolve policy or risk-level Markdown from the PR head.

## Comparison (Claude Approvals vs this route)

| Topic | Claude Approvals / classifiers | oblt-aw `pr-risk-classifier` |
| --- | --- | --- |
| Fit with Automerge | Approves / comments; label bridge needs trusting Claude’s app | Built to emit allowlisted trigger labels into the Automerge path |
| Shadow for label → Automerge | Observe mode strips `labels` | `mode: comment-only`, then `apply-label` |
| Fleet / ops | Separate Claude org + GitHub App | Same Control Plane, Vault tokens, distribute, APM resolve |

Decision recorded in [#2737](https://github.com/elastic/oblt-aw/issues/2737): implement this route for Nightshift / non-dependency Automerge.

## Configuration

Permissions:

- **Workflow:** `contents: read`.
- **Job `pr-risk-classifier`:** `actions: read`, `contents: read`, `issues: write`, `pull-requests: write`, `copilot-requests: write`, `id-token: write`.
- **Jobs `highest-risk-comment` / `reconcile-labels`:** `pull-requests: write`, `id-token: write` when minting Vault tokens.

## API / Interface

Wrapper `workflow_call` inputs: `shared-proceed`, `shared-org-key`, `shared-token-policy`, `shared-allowed-pr-authors-json`.

Lock inputs passed by the wrapper:

- `additional-instructions` — resolved consumer instructions + Effective Policy
- `classification-labels` — allowlist from APM (empty in comment-only / no labels)
- `setup-commands` — forced empty for v1
- `github-token-policy` — from `shared-token-policy`
- `model` — from resolve / framework default

## See also

- User guide: [Get a risk classification for any PR](../user-guide/pr-risk-classifier.md)
- Configure: [Configure the PR risk classification agentic workflow](../user-guide/configure-pr-risk-classifier.md)
- [PR event routing](obs-aw-event-pull-request.md)
- [Define local AI assets](../user-guide/local-ai-assets.md)
- [Automerge any PR based on conditions](../user-guide/automerge-any-pr.md)
- [Automerge user journeys](../user-guide/automerge-user-journeys.md)
- [Dependency review](obs-aw-dependency-review.md) (sibling risk-ceiling pattern)
- [Add a new agentic workflow](../admin-guide/add-a-new-agentic-workflow.md)
