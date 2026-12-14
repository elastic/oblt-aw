# Workflow: `obs-aw-resource-not-accessible-by-integration-fixer.yml`

## Overview

Source file: [.github/workflows/obs-aw-resource-not-accessible-by-integration-fixer.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-resource-not-accessible-by-integration-fixer.yml)

This reusable workflow executes issue-based fixes for issues labeled as ready to fix in the Resource Not Accessible by Integration flow.

## Prerequisites

- Triggered via `workflow_call`.
- Issue labels must include:
  - `oblt-aw/ai/fix-ready`
  - `oblt-aw/triage/res-not-accessible-by-integration`

## Usage

The job `res-not-accessible-integration-fixer` calls:

- [`./.github/workflows/gh-aw-issue-fixer.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml) (source: [gh-aw-issue-fixer](gh-aw-issue-fixer.md))

It passes `additional-instructions` and `model` from `resolve-apm-assets`, `github-token-policy`, and `allowed-bot-users` set to the framework issue author list (`shared-allowed-issue-authors-csv`). The lock uses that list for `on.bots` and GitHub MCP `trusted-users`. The `model` value comes from consumer `apm.yml` `inputs.model` and falls back to `gpt-5.3-codex`.

Configured instructions require:

- workflow `if:` already enforced label gates — do not refuse solely because shell `gh` cannot re-check labels
- read the issue and triage plan via GitHub MCP / `github` CLI; mandatory safe-output tool before finishing
- strict execution of triage-generated plan
- least-privilege permission fixes
- draft PR first, then ready-for-review after validation
- reviewer request to [elastic/observablt-ci](https://github.com/orgs/elastic/teams/observablt-ci)
- no auto-merge

`notify-no-pr` comments on the source issue when the lock succeeds without a `created_pr_number`. The lock imports `obs-defaults.md`, which turns off failure meta-issues, so empty bailouts do not open a separate issue.

The nested lock workflow mints an OIDC ephemeral token when `github-token-policy` is non-empty so pull requests and comments re-trigger downstream routes.

Workflow-specific prompt text lives in `platform-additional-instructions` on this wrapper. Shared GitHub-read/safe-output contract plus draft, review, and merge policy is composed from framework fragments under `workflows.resource-not-accessible-by-integration.inner-workflows.obs-aw-resource-not-accessible-by-integration-fixer.yml` in [`config/obs/instruction-fragment-map.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/instruction-fragment-map.json) (see [instruction fragments](../architecture/instruction-fragments.md)). Detector and triage wrappers do not load those fixer fragments.

## Configuration

Permissions:

- `actions: read`
- `contents: write`
- `discussions: write`
- `issues: write`
- `pull-requests: write`
- `id-token: write`

## API / Interface

`workflow_call` contract:

- Required inputs: `shared-proceed`, `shared-allowed-pr-authors-json`, `shared-allowed-pr-authors-csv`, `shared-allowed-issue-authors-json`, `shared-allowed-issue-authors-csv`, and `shared-token-policy`.
- No `workflow_call.secrets`: `GITHUB_TOKEN` is system-reserved and cannot be declared. Callers must not use `secrets: inherit` or map `GITHUB_TOKEN`. Local jobs and the nested lock use the automatic `secrets.GITHUB_TOKEN` / `github.token`.

## Cutover and rollback

Before [#2646](https://github.com/elastic/oblt-aw/issues/2646), job `res-not-accessible-integration-fixer` called `elastic/ai-github-actions/.github/workflows/gh-aw-issue-fixer.lock.yml@main`. It now calls the same in-repo lock as [Issue Fixer](obs-aw-issue-fixer.md). Route-specific instructions stay in this wrapper.

What changed for this route:

- The `report-failure-as-issue: false` input is gone. `obs-defaults.md` sets the same behavior inside the lock.
- The wrapper now forwards `model` from APM.
- The PR footer links to the oblt-aw README instead of the upstream footer.

To roll back, revert the PR that made the cutover. If you edit the wrapper by hand instead, set job `res-not-accessible-integration-fixer` back to `uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-fixer.lock.yml@main`, remove `model`, and add back `report-failure-as-issue: false`. Keep `allowed-bot-users`, because the upstream lock accepts it too. `tests/integration/test_issue_fixer.py` fails on purpose after a rollback, so update or skip it in the same change.

## References

- Lock source: [gh-aw-issue-fixer](gh-aw-issue-fixer.md)
- Routing rules: [docs/routing/resource-not-accessible-by-integration-routing.md](../routing/resource-not-accessible-by-integration-routing.md)
- Upstream source (rollback target): [elastic/ai-github-actions `gh-aw-issue-fixer.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml)
