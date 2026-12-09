# Workflow: `obs-aw-resource-not-accessible-by-integration-triage.yml`

## Overview

Source file: [.github/workflows/obs-aw-resource-not-accessible-by-integration-triage.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-resource-not-accessible-by-integration-triage.yml)

This reusable workflow triages issues that carry the detector label `oblt-aw/detector/res-not-accessible-by-integration` for the `Resource not accessible by integration` problem class and prepares fix-ready issues.

## Prerequisites

- Triggered via `workflow_call` on `issues` `labeled` when the applied label is `oblt-aw/detector/res-not-accessible-by-integration`.

## Usage

The job `res-not-accessible-integration-triage` calls:

- [`./.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml) (in-repo lock, relative path; see [gh-aw-issue-triage.md](gh-aw-issue-triage.md))

The nested workflow receives **`classification-labels`** for `oblt-aw/triage/res-not-accessible-by-integration`, `oblt-aw/triage/other`, `oblt-aw/triage/needs-info`, and `oblt-aw/ai/fix-ready`.

Configured instructions define:

- classification criteria for Resource Not Accessible by Integration issues
- labels: `oblt-aw/triage/res-not-accessible-by-integration`, `oblt-aw/triage/other`, `oblt-aw/triage/needs-info`
- when to set `oblt-aw/ai/fix-ready`
- required resolution plan structure

The nested lock workflow mints an OIDC ephemeral token when `github-token-policy` is non-empty in the same job that applies labels, so `oblt-aw/ai/fix-ready` re-triggers the fixer route.

## Configuration

Permissions:

- **Workflow default:** `contents: read`
- **Job `res-not-accessible-integration-triage`:** `actions: read`, `contents: read`, `discussions: write`, `issues: write`, `pull-requests: write`, `id-token: write`

## API / Interface

The wrapper passes these inputs to the lock:

- `additional-instructions`: resolved platform, framework, and consumer instructions from `aw-resolve-agentic-assets`
- `allowed-bot-users`: `inputs.shared-allowed-issue-authors-csv`, built from [allowed_issue_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_issue_authors.json)
- `classification-labels`: `oblt-aw/triage/res-not-accessible-by-integration`, `oblt-aw/triage/other`, `oblt-aw/triage/needs-info`, `oblt-aw/ai/fix-ready`
- `github-token-policy`: `inputs.shared-token-policy`
- `model`: `resolved-inputs-json.model` from `apm.yml`, or `gpt-5.3-codex` when unset

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-issue-triage.lock.yml` instead of `elastic/ai-github-actions/...@main` ([#2648](https://github.com/elastic/oblt-aw/issues/2648)). Event routing, labels, and instructions are unchanged. The wrapper no longer passes `report-failure-as-issue`, because the in-repo lock turns failure issues off through [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) and does not declare that input.

**Rollback:** point the `res-not-accessible-integration-triage` job back at the previous upstream lock and add the failure-reporting override again:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-triage.lock.yml@main
with:
  # keep the existing allowed-bot-users, classification-labels,
  # additional-instructions, github-token-policy, and model inputs
  report-failure-as-issue: false
```

Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

## References

- In-repo source: [gh-aw-issue-triage.md](gh-aw-issue-triage.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml)
- Routing rules: [docs/routing/resource-not-accessible-by-integration-routing.md](../routing/resource-not-accessible-by-integration-routing.md)
