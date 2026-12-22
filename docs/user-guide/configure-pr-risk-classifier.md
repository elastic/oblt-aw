---
navigation_title: Configure PR risk classification
description: Configure PR Risk Classifier from the Control Plane dashboard and root apm.yml — risk-level Markdown, actuation mode, label ceiling, authors, forks, and Automerge trigger labels.
applies_to: {}
---

# Configure the PR risk classification agentic workflow

## Overview

**PR Risk Classifier** (`obs:pr-risk-classifier`) classifies allow-listed pull requests. Configuration has two layers:

1. **Control Plane dashboard** — enable or disable the workflow for your repository.
2. **Consumer policy and Markdown in root `apm.yml`** — actuation knobs (`mode`, `max-risk-for-label`, `trigger-labels`, `authors`, `forks`) plus risk-level meanings via `additional-instructions` or fragments.

You can also set a model override under the same workflow block. Shared `apm.yml` features: [Define local AI assets](local-ai-assets.md).

PR Risk Classifier does **not** approve or merge. Automerge (separate enablement) can use a trigger label later. Enablement journey and what you see on the PR: [Get a risk classification for any PR](pr-risk-classifier.md).

```mermaid
flowchart TD
  A[Enable obs:pr-risk-classifier on dashboard] --> B[apm.yml risk-level Markdown + optional policy]
  B --> C[Author opens or updates a PR]
  C --> D{Author and fork policy ok?}
  D -->|no| Z[Soft-skip]
  D -->|yes| E{Risk-level Markdown on PR base?}
  E -->|no| F[Skip model; comment risk high; no label]
  E -->|yes| G[Agent classifies]
  G --> H{mode apply-label and risk at or below max-risk-for-label?}
  H -->|yes| I[Apply one allowlisted Automerge trigger label]
  H -->|no| J[No trigger label]
```

## Prerequisites

- The repository is registered and Observability pull-request clients are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Enable or disable an agentic workflow](enable-a-new-workflow.md)).
- For `apm.yml` policy, you know your org key (for example `obs`) under `x-oblt-aw.<org>` ([Define local AI assets](local-ai-assets.md)).

## Enable PR Risk Classifier on the Control Plane dashboard

1. Open the Control Plane dashboard issue.
2. Check **PR Risk Classifier** (`obs:pr-risk-classifier`). GitHub saves on click.
3. Wait for the next matching PR (`opened`, new commits, or reopen). Checking the box does not run the agent by itself.

Who is routed: control-plane bots plus any consumer `authors` / `forks` policy. Details: [Get a risk classification for any PR](pr-risk-classifier.md#when-it-runs).

## Consumer policy (`apm.yml`)

Under `x-oblt-aw.<org>.workflows.pr-risk-classifier` on the PR **base** (usually the default branch). Resolve reads that ref — never the PR head — same trust model as Automerge and Dependency Review.

Workflow contract: [obs-aw-pr-risk-classifier](../workflows/obs-aw-pr-risk-classifier.md).

### Actuation knobs (`policy`)

| Key | Default when unset | Meaning |
| --- | --- | --- |
| `trigger-labels` | `[]` | Allowlisted Automerge trigger labels this workflow may apply. Non-empty lists are also stripped before each classify run |
| `mode` | `comment-only` | `comment-only` never labels; `apply-label` may label when eligible |
| `max-risk-for-label` | `low` | Highest verdict (`low` / `medium` / `high`) that may receive a label |
| `authors` | `allow-list` with no extras | Control-plane bots always pass; `allow-list` appends logins; `author-association` allows matching associations |
| `forks` | `disabled` | Same-repo only. Set `mode: author-association` and list associations (for example `MEMBER`) to allow forks |

Fork heads: leave `forks.mode` at `disabled` unless you have a trusted execution path. On a normal fork `pull_request` run, write jobs that need an OIDC ephemeral token (comments, labels) often cannot mint one. Pre-authz asset resolve also skips APM package install / token mint on fork heads so denied forks soft-skip at decide instead of failing create-token. A provenance-checked trusted path is out of scope for the default client trigger today.

Invalid values fail asset resolve (fail closed). Put labels, mode, max-risk, authors, and forks in YAML only — not in Markdown. Prefer classifier-only label names when you share Automerge with other publishers.

Start with `mode: comment-only` and an empty `trigger-labels` list so you only get comments. Switch to `apply-label` with dedicated classifier labels after the verdicts look right.

Resolve exports these actuation/authz knobs to wrapper gates as `mode`, `max-risk-for-label`, `authors-json`, and `forks-json` inputs.

### Risk-level meanings (Markdown)

Define what each band means with `additional-instructions` or `additional-instructions-fragments` under `workflows.pr-risk-classifier` (not under `common` alone). The wrapper only treats definitions as present when resolve reports `asset-source` as `workflow` or `inner-workflow`. Resolve injects an **Effective Pr-Risk-Classifier Policy** block for the actuation knobs.

Without that Markdown on the PR base (or with definitions that resolve only from `common`), an enabled run fail-closes: the model is skipped, the comment is **high**, and no trigger label is applied. Details: [Get a risk classification for any PR](pr-risk-classifier.md#fail-closed-when-risk-definitions-are-missing).

### Example

```yaml
x-oblt-aw:
  version: 1
  obs:
    fragments:
      pr-risk-levels: .github/ai/fragments/pr-risk-levels.md
    common: {}
    workflows:
      pr-risk-classifier:
        additional-instructions-fragments:
          - pr-risk-levels
        policy:
          mode: comment-only
          max-risk-for-label: low
          # Leave trigger-labels empty (or omit) for a comments-only pilot.
          # When switching to apply-label, list dedicated classifier labels only.
          authors:
            mode: allow-list
            allow-list:
              - your-github-login
          forks:
            mode: disabled
            # Or allow member forks:
            # mode: author-association
            # author-associations:
            #   - MEMBER
            #   - OWNER
```

Example fragment content (meanings only):

```markdown
## low

Docs-only or test-fixture paths that do not change production runtime.

## medium

Single-service changes with a clear rollback path.

## high

Cross-cutting, secrets, workflow trust, or anything unclear — prefer high.
```

More on fragments and overrides: [Define local AI assets](local-ai-assets.md).

## Optional local AI assets

Put risk-level Markdown and fragments on `workflows.pr-risk-classifier` only. Instructions that resolve solely from `common` do not count as risk definitions for this route.

Under `workflows.pr-risk-classifier` you can set:

| Asset | Typical use |
|-------|-------------|
| `inputs.additional-instructions` or fragments | Risk-level meanings and repo-specific classification guidance |
| `inputs.model` | Override the framework default model |

`setup-commands` are unused for v1 (the wrapper forces them empty). Full override rules: [Define local AI assets](local-ai-assets.md). A `workflows.pr-risk-classifier` block **replaces** `common` for that run — copy any shared instructions you still need into the override.

## How it works with Automerge

| Piece | Role |
|-------|------|
| PR Risk Classifier | Comments a verdict and may apply one allowlisted trigger label |
| Automerge parent (`obs:automerge`) | Turns Automerge on for the repository |
| Collection (often `obs:automerge:all-files`) | Allows non-dependency paths to proceed when policy matches |

List the same trigger label under Automerge `trigger-labels`. If you set Automerge `label-actors.allow`, put **actor logins** there (for example `elastic-vault-github-plugin-prod[bot]`), not label names. Label alone does not merge. Automerge policy: [Configure Automerge](configure-automerge.md). How-to: [Automerge any PR based on conditions](automerge-any-pr.md).

## Check that configuration applied

1. Open or update a matching PR whose author and fork pass policy and whose base has your risk-level Markdown.
2. In the Actions run, confirm the resolve job saw your manifest and that the agent (or fail-closed) comment shows the expected verdict shape.
3. For `apply-label`, confirm Labels match the ceiling: stricter `max-risk-for-label: low` should withhold the label when the verdict is `medium` or `high`.

## Related

- [Configure Automerge](configure-automerge.md) — Automerge dashboard and `apm.yml` policy
- [Define local AI assets](local-ai-assets.md) — instructions, model, setup, and where policy lives
- [Get a risk classification for any PR](pr-risk-classifier.md) — enablement, comments, troubleshooting
- [obs-aw-pr-risk-classifier](../workflows/obs-aw-pr-risk-classifier.md)
