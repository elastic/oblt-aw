# Configure the Dependency Review agentic workflow

## Overview

**Dependency Review** (`obs:dependency-review`) analyzes allow-listed bot dependency pull requests. Configuration has two layers:

1. **Control Plane dashboard** — enable or disable the workflow for your repository.
2. **Consumer policy in root `apm.yml`** — optional `max-merge-ready-risk` ceiling for when the agent may apply `oblt-aw/ai/merge-ready`, and optional `require-ready-for-review` to skip draft PRs.

You can also add local AI assets (extra instructions, model, setup). Those are shared `apm.yml` features, not Dependency Review–only policy.

Dependency Review does **not** merge the PR. Automerge (separate enablement) can use the merge-ready label later. Enablement journey and what you see on the PR: [Get Dependency Review on pull requests](dependency-review.md).

```mermaid
flowchart TD
  A[Enable obs:dependency-review on dashboard] --> B[Optional: apm.yml dependency-review.policy]
  B --> C[Allowed bot dependency PR]
  C --> D[Agent analyzes the PR]
  D --> E{Overall risk at or below max-merge-ready-risk and gates pass?}
  E -->|yes| F[Apply oblt-aw/ai/merge-ready]
  E -->|no| G[No merge-ready label]
```

## Prerequisites

- The repository is registered and Observability pull-request clients are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Enable or disable an agentic workflow](enable-a-new-workflow.md)).
- For `apm.yml` policy, you know your org key (for example `obs`) under `x-oblt-aw.<org>` ([Define local AI assets](local-ai-assets.md)).

## Enable Dependency Review on the Control Plane dashboard

1. Open the Control Plane dashboard issue.
2. Check **Dependency Review** (`obs:dependency-review`). GitHub saves on click.
3. Wait for the next matching bot PR (`opened`, new commits, reopen, or `ready_for_review`). Checking the box does not run the agent by itself.

Who is routed: authors on [`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json). Details: [Get Dependency Review on pull requests](dependency-review.md#when-it-runs).

## Consumer policy (`apm.yml`)

Optional under `x-oblt-aw.<org>.workflows.dependency-review.policy` in root `apm.yml`. Resolve reads the PR **base** SHA (same trust model as Automerge policy), so a dependency bump cannot raise its own risk ceiling from the PR head.

Workflow contract: [obs-aw-dependency-review — consumer risk ceiling](../workflows/obs-aw-dependency-review.md#consumer-risk-ceiling-apmyml).

### `max-merge-ready-risk`

Highest overall risk band that may receive `oblt-aw/ai/merge-ready`.

| Value | Effect |
|-------|--------|
| `low` | Only **low** overall risk may get the label |
| `low-to-moderate` | **Default** when the policy block is omitted — **low** or **low-to-moderate** |
| `moderate` | **low**, **low-to-moderate**, or **moderate** may get the label |

Do **not** set `high` — it is not a valid APM value and never receives the label. When `policy` is present, `max-merge-ready-risk` must be an exact allowed value; typos, whitespace, or unknown values fail asset resolve (they do not silently widen to the default).

Hard blockers remain even when risk is at or below the ceiling: breaking changes that affect this repository. Ecosystem check warnings stay in the analysis comment but do not withhold the label by themselves.

### `require-ready-for-review`

When `true`, Dependency Review skips while the pull request is still a draft and runs when the PR is ready (including the `ready_for_review` event). When `false` or omitted, drafts and ready PRs are both eligible. Non-boolean values fail asset resolve.

### Example

```yaml
x-oblt-aw:
  version: 1
  obs:
    common: {}
    workflows:
      dependency-review:
        policy:
          max-merge-ready-risk: moderate
          require-ready-for-review: true
```

Resolve injects an **Effective Dependency Review Policy** block so the agent sees the active ceiling and draft gate.

## Optional local AI assets

Under the same `workflows.dependency-review` block (or `common` when you have no workflow override), you can set:

| Asset | Typical use |
|-------|-------------|
| `inputs.additional-instructions` or fragments | Repo-specific review guidance |
| `inputs.model` | Override the framework default model |
| `setup-commands` | Prep the consumer checkout before the agent |

Full override rules and examples: [Define local AI assets](local-ai-assets.md). A `workflows.dependency-review` block **replaces** `common` for that run — copy any shared setup or instructions you still need into the override.

## How it works with Automerge

| Piece | Role |
|-------|------|
| Dependency Review | Reviews the bot PR and may apply `oblt-aw/ai/merge-ready` within your risk ceiling |
| Automerge parent (`obs:automerge`) | Turns Automerge on for the repository |
| Automerge collection | Allows that file collection to proceed |

Label alone does not merge. Automerge still needs the parent toggle, a matching collection, and its own validation path. Automerge policy (labels, authors, forks, paths, weekdays): [Configure Automerge](configure-automerge.md).

## Check that configuration applied

1. Open or update a matching bot dependency PR.
2. In the Actions run, confirm the resolve job saw your manifest and that the agent comment (or Effective Policy block in inputs) shows the expected `max-merge-ready-risk`.
3. Confirm Labels Applied matches the ceiling: stricter `low` should withhold the label when overall risk is `low-to-moderate`.

## Related

- [Configure Automerge](configure-automerge.md) — Automerge dashboard and `apm.yml` policy
- [Define local AI assets](local-ai-assets.md) — instructions, model, setup, and where policy lives
- [Dependency Review routing](../routing/dependency-review-routing.md)
- [Get Dependency Review on pull requests](dependency-review.md) — enablement, comments, troubleshooting
- [obs-aw-dependency-review](../workflows/obs-aw-dependency-review.md)
