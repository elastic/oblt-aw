# Workflow: `obs-aw-dependency-review.yml`

## Overview

Source file: [.github/workflows/obs-aw-dependency-review.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-dependency-review.yml)

Reusable wrapper that calls the Observability-owned Dependency Review lock in this repository. Client `trigger-obs-aw-pull-request.yml` routes allowed-author `pull_request` events here when prelude allows `obs:dependency-review`.

Landing home for this primitive (under [#2098](https://github.com/elastic/oblt-aw/issues/2098) / [#1876](https://github.com/elastic/oblt-aw/issues/1876)): **`elastic/oblt-aw`**.

Instruction ownership for this import: **Merge**. Noop / CVE / merge-ready / GitHub-read safe-output rules live in [`.github/workflows/gh-aw-dependency-review.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.md). The framework fragment map no longer composes a dependency-review layer; `aw-resolve-agentic-assets` only merges consumer APM instructions.

## Prerequisites

- Triggered via `workflow_call` from the pull_request event orchestrator (`obs-aw-event-pull-request.yml` ← client `trigger-obs-aw-pull-request.yml`).
- Allow list for the route `if:` condition still comes from prelude / [config/obs/allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json). Bot actors accepted by the lock are synced from that same file onto the GH-AW source (`make sync-allowed-pr-authors`).

## Usage

Ingress routes here when:

- `github.event_name == 'pull_request'`,
- action is `opened` / `synchronize` / `reopened` / `ready_for_review`,
- author is on the allowed PR authors list, and
- Control Plane dashboard gate passes for registry id `dependency-review` (`enabled-workflows` contains `obs:dependency-review`).

When consumer APM sets `require-ready-for-review: true`, the wrapper also skips the agent while `github.event.pull_request.draft` is true (policy is read from the PR base SHA).

On shared allow-listed bot PRs, this route takes preference over PR Risk Classifier: the pull-request event orchestrator skips the classifier job when Dependency Review is enabled for that author, so only Dependency Review posts the risk / merge-ready story.

The job `dependency-review` calls:

```yaml
uses: ./.github/workflows/gh-aw-dependency-review.lock.yml
```

Edit the GH-AW source [`.github/workflows/gh-aw-dependency-review.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.md) and compile with `make compile-aw-check` from the repository root (do not hand-edit the lock). Source frontmatter prefers minted `create-token` outputs for tool/checkout tokens, but safe-outputs `github-token` is secrets-only (`secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN`) because conclusion shares that expression and cannot mint `create-token`. `make compile-aw` still runs `scripts/wire_ephemeral_token.py` to wire minted tokens into eligible compiled env bindings and add `id-token: write` when `github-token-policy` is set.

### Opinionated vs preserved

| Opinionated (Observability-owned) | Preserved as lock inputs |
|-----------------------------------|--------------------------|
| Model, failure-issue suppression, and trusted-user baseline via [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) (trusted-users overridden on the workflow to the Obs allow list) | `additional-instructions` (from `aw-resolve-agentic-assets`) |
| Comment footer via [`.github/workflows/gh-aw-fragments/messages-footer.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/messages-footer.md) | `setup-commands` (joined from consumer `apm.yml` when non-empty) |
| Bots + hardcoded `oblt-aw/ai/merge-ready` allowlist via [safe-output-add-labels-merge-ready.md](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/safe-output-add-labels-merge-ready.md) (not a lock input) | `github-token-policy` (from `shared-token-policy`) |
| Noop / CVE / merge-ready / GitHub-read rules in the prompt body | |

`notify-no-comment` runs when the lock succeeds with an empty `comment_id` and **upserts** a single comment on the **triggering PR** (marker `obs-aw-dependency-review:notify-no-comment`) with the latest run URL and retry guidance. Re-runs on the same PR update that comment instead of posting duplicates. Failure-issue suppression comes from `obs-defaults` (no `report-failure-as-issue` lock input).

## Labeling and Actions commit verification

Observability-owned labeling rules live in [`.github/workflows/gh-aw-dependency-review.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.md) (Steps 3a / 4). Hard blockers for `oblt-aw/ai/merge-ready` are: overall risk above the consumer **max-merge-ready-risk** ceiling (or **high**), and breaking changes that affect this repository. Secondary ecosystem checks are reported in the analysis table but do **not** withhold the label.

### Consumer risk ceiling (`apm.yml`) [consumer-risk-ceiling-apmyml]

Optional under `x-oblt-aw.<org>.workflows.dependency-review.policy` (user guide: [Configure Dependency Review](../user-guide/configure-dependency-review.md); also [Define local AI assets](../user-guide/local-ai-assets.md)):

| `max-merge-ready-risk` | Meaning | Merge-ready when overall risk is |
| --- | --- | --- |
| `low` | Strictest ceiling | **low** only |
| `low-to-moderate` | **Default** when the policy block is omitted | **low** or **low-to-moderate** |
| `moderate` | Opt-in higher ceiling | **low**, **low-to-moderate**, or **moderate** |

| `require-ready-for-review` | Meaning |
| --- | --- |
| `false` (default when omitted) | Drafts and ready PRs are both eligible |
| `true` | Skip Dependency Review while the PR is draft; run when the PR is ready |

**`high` cannot be set** in APM and never receives `oblt-aw/ai/merge-ready`. When `policy` is present, `max-merge-ready-risk` must be an exact allowed value; malformed or missing values fail resolve instead of falling back to a broader default. `require-ready-for-review` must be a boolean when set. Resolve always injects an **Effective Dependency Review Policy** block so the agent sees the active ceiling and draft gate. The wrapper passes `consumer-ref` as the PR **base** SHA (same trust model as automerge policy), so a dependency bump cannot raise its own risk ceiling or flip draft gating from the PR head.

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

### Actions commit verification

Summary of the Actions commit-verification contract ([#2097](https://github.com/elastic/oblt-aw/issues/2097), labeling relaxation in [#1943](https://github.com/elastic/oblt-aw/issues/1943)):

| `actions-commit-verification.json` pin | Ecosystem commit check | `oblt-aw/ai/merge-ready` |
|----------------------------------------|------------------------|--------------------------|
| `verified: true` | Pass | Allowed when risk ceiling and breaking-change gates pass |
| `verified: false` | Fail (advisory) | Document in the table; does **not** withhold the label alone |
| `verified: null` / missing pin / collector `error` | Unavailable | Call `missing_data` / `report_incomplete` — do **not** inflate risk to **moderate** solely for this, and do not soft-withhold the label while claiming an eligible risk band |

A pre-agent runner step fetches `scripts/obs/collect_actions_commit_verification.py` from an immutable `elastic/oblt-aw` commit into `RUNNER_TEMP` (never from the PR checkout), verifies its SHA-256, then writes `actions-commit-verification.json` via GitHub REST (`GET /repos/{owner}/{repo}/commits/{sha}`). The agent must prefer that file over MCP `get_commit` (MCP omits `commit.verification` and caused false negatives).

**Not testable in PR** and pin-format warnings (including accepted mutable tags under `github/*`, `actions/*`, and `elastic/*`) are also advisory for labeling.

### Release notes fetch and merge-ready

Step 3b in the lock prompt requires GitHub MCP release tools first (`get_release_by_tag` / `list_releases` / `get_latest_release`, one retry on empty/error). MCP list/latest selection is restricted to an **exact-equivalent** tag for the target new version (e.g. `1.2.3` ↔ `v1.2.3`); newer or adjacent releases must not be used as a notes substitute. Then `web-fetch` on release/compare URLs from Dependabot metadata, then local commit metadata only. Shell `curl` / `wget` / unauthenticated `gh` to GitHub HTTP endpoints are forbidden (Copilot CLI URL gates deny them under `--no-ask-user`).

Missing upstream release-note body after that chain must be documented under Changelog highlights. It must **not** be reported as Breaking changes ⚠️, must **not** alone raise risk above **low-to-moderate**, and must **not** soft-withhold `oblt-aw/ai/merge-ready` when overall risk is within the Effective Policy ceiling and the breaking-change gate passes.

## Failure mode (empty safe outputs)

If the agent exits with text only and zero safe outputs, the lock may still report success with an empty `comment_id`. `notify-no-comment` then upserts a human-visible comment on the PR (run URL + retry guidance). Retry by pushing a new commit to the PR branch (or close/reopen) so `pull_request` re-runs dependency-review.

## Configuration

Permissions:

- **Workflow:** `contents: read`.
- **Job `dependency-review`:** `actions: read`, `contents: read`, `issues: write`, `pull-requests: write`, `copilot-requests: write`, `id-token: write` (OIDC for in-lock `create-token`).
- **Job `notify-no-comment`:** `pull-requests: write`.

## API / Interface

Wrapper `workflow_call` contract:

- Inputs: `shared-proceed`, required `shared-org-key`, and `shared-token-policy` (allow-list inputs were dropped from the wrapper after bots were hardcoded on the lock).
- `shared-org-key` is forwarded to `aw-resolve-agentic-assets` as `org-key` to resolve org-scoped identity and asset wiring.

Lock inputs passed by the wrapper:

- `additional-instructions` — resolved consumer instructions
- `setup-commands` — `join(fromJSON(resolved-setup-commands-json), fromJSON('"\n"'))` from resolve
- `github-token-policy` — from `shared-token-policy`

The lock hardcodes the add-labels allowlist to `oblt-aw/ai/merge-ready` in the merge-ready fragment (no `classification-labels` input). Callers cannot widen the allowlist.

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-dependency-review.lock.yml` (inherits caller pin) instead of `elastic/ai-github-actions/...@main`. Event routing and Control Plane dashboard id are unchanged.

**Rollback:** point the wrapper job back at the previous upstream lock:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-dependency-review.lock.yml@main
```

and restore any upstream-required inputs (`allowed-bot-users`, `classification-labels`, `report-failure-as-issue`) if needed. Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

**Model selection:** default comes from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md). Consumers override with `x-oblt-aw.<org>.….inputs.model` in `apm.yml` (see [Choose a model](../user-guide/local-ai-assets.md#choose-a-model-for-your-workflow)). The wrapper forwards `resolved-inputs-json.model` into the lock.

**Integration (no live model):** fixtures and wiring checks for resolve → wrapper → lock inputs live under [`testdata/agentic/dependency-review/`](https://github.com/elastic/oblt-aw/tree/main/testdata/agentic/dependency-review) and [`tests/integration/test_dependency_review.py`](https://github.com/elastic/oblt-aw/blob/main/tests/integration/test_dependency_review.py).

**E2E:** production path on **`elastic/oblt-aw`** via [`.github/workflows/e2e-dependency-review.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-dependency-review.yml) (`workflow_dispatch` / `workflow_call` from `e2e-all.yml`). Live happy path: Vault-authored Actions pin-bump PR → dependency-review comment + `oblt-aw/ai/merge-ready`. See [dependency-review-e2e](../testing/dependency-review-e2e.md).

## References

- User guide: [Get Dependency Review on pull requests](../user-guide/dependency-review.md)
- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `dependency-review`
- Routing: [docs/routing/dependency-review-routing.md](../routing/dependency-review-routing.md)
- In-repo source: [`.github/workflows/gh-aw-dependency-review.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.md)
- In-repo lock: [`.github/workflows/gh-aw-dependency-review.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.lock.yml)
- Shared model defaults: [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-dependency-review.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-dependency-review.lock.yml)
