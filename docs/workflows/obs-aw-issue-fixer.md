# Workflow: `obs-aw-issue-fixer.yml`

## Overview

Source file: [.github/workflows/obs-aw-issue-fixer.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-issue-fixer.yml)

Reusable wrapper that calls the in-repo issue-fixer lock [`gh-aw-issue-fixer`](gh-aw-issue-fixer.md). The client template `trigger-obs-aw-issue-fixer.yml` calls this workflow on `issue_comment` when prelude allows `obs:issue-fixer` and route guards pass.

## Prerequisites

- Triggered via `workflow_call` from `trigger-obs-aw-issue-fixer.yml` client templates.
- Triggering issue comment must start with `/ai implement` (for example, `/ai implement` or `/ai implement this`).
- Triggering comment author association must be one of: `OWNER`, `MEMBER`, `COLLABORATOR`.
- Issue must not include specialized detector, triage, or onboard markers:
  - title starting with `[onboard]`
  - `oblt-aw/onboard/repository`
  - `oblt-aw/detector/security`
  - `oblt-aw/detector/res-not-accessible-by-integration`
  - `oblt-aw/triage/security-*`
  - `oblt-aw/triage/res-not-accessible-by-integration`

## Usage

Ingress routes here when:

- `github.event_name == 'issue_comment'` and `github.event.action == 'created'`, and
- comment is on an issue (not a PR), and
- `startsWith(github.event.comment.body, '/ai implement')`, and
- `github.event.comment.author_association` is `OWNER`, `MEMBER`, or `COLLABORATOR`, and
- issue is not an onboard-repository issue (title `[onboard]…` or label `oblt-aw/onboard/repository`), and
- issue labels do not match the specialized security or resource-not-accessible fixer routes, and
- Control Plane dashboard gate passes for registry id `issue-fixer` (`enabled-workflows` contains `obs:issue-fixer`).

The job `run` calls:

- [`./.github/workflows/gh-aw-issue-fixer.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml) (source: [gh-aw-issue-fixer](gh-aw-issue-fixer.md))

It passes `additional-instructions` and `model` from `resolve-apm-assets`, plus `github-token-policy`. The `model` value comes from consumer `apm.yml` `inputs.model` and falls back to `gpt-5.3-codex`.

Configured instructions require:

- workflow `if:` already enforced `/ai implement` and association gates — do not refuse solely because shell `gh` cannot re-check them
- read the issue and triage plan via GitHub MCP / `github` CLI; mandatory safe-output tool before finishing
- strict execution of the issue's triage-generated resolution plan as the source of truth
- draft PR first, then ready-for-review after validation
- reviewer request to [elastic/observablt-ci](https://github.com/orgs/elastic/teams/observablt-ci)
- no auto-merge

`notify-no-pr` comments on the source issue when the lock succeeds without a `created_pr_number`. The lock imports `obs-defaults.md`, which turns off failure meta-issues, so empty bailouts do not open a separate issue.

The nested lock workflow mints an OIDC ephemeral token when `github-token-policy` is non-empty so pull requests and comments re-trigger downstream routes.

Workflow-specific prompt text lives in `platform-additional-instructions` on this wrapper. Shared GitHub-read/safe-output contract plus draft, review, and merge policy is composed from framework fragments mapped under `workflows.issue-fixer` in [`config/obs/instruction-fragment-map.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/instruction-fragment-map.json) (see [instruction fragments](../architecture/instruction-fragments.md)).

## Configuration

Permissions:

- top-level: `contents: read`
- job `run`: `actions: read`, `contents: write`, `discussions: write`, `issues: write`, `pull-requests: write`, `id-token: write`
- job `request-reviewers`: `pull-requests: write`
- job `notify-no-pr`: `issues: write`

## API / Interface

`workflow_call` contract:

- Required inputs: `shared-proceed`, `shared-allowed-pr-authors-json`, `shared-allowed-pr-authors-csv`, `shared-allowed-issue-authors-json`, `shared-allowed-issue-authors-csv`, and `shared-token-policy`.
- No `workflow_call.secrets`: `GITHUB_TOKEN` is system-reserved and cannot be declared. Callers must not use `secrets: inherit` or map `GITHUB_TOKEN`. Local jobs and the nested lock use the automatic `secrets.GITHUB_TOKEN` / `github.token`.

This generic path does not pass `allowed-bot-users`, so the lock uses its default (`github-actions[bot]`) instead of the framework issue author list.

## Cutover and rollback

Before [#2646](https://github.com/elastic/oblt-aw/issues/2646), job `run` called `elastic/ai-github-actions/.github/workflows/gh-aw-issue-fixer.lock.yml@main`. It now calls the in-repo lock with a relative path, so consumers pick up lock changes with the same oblt-aw ref as the wrapper.

What changed for this route:

- The `report-failure-as-issue: false` input is gone. `obs-defaults.md` sets the same behavior inside the lock.
- The wrapper now forwards `model` from APM.
- The PR footer links to the oblt-aw README instead of the upstream footer.

To roll back, revert the PR that made the cutover. If you edit the wrapper by hand instead, set job `run` back to `uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-fixer.lock.yml@main`, remove `model`, and add back `report-failure-as-issue: false`. The upstream lock does not declare `model`, and `scripts/validate_aw_workflow_report_failure_as_issue.py` requires `report-failure-as-issue: false` for non-exempt locks. `tests/integration/test_issue_fixer.py` fails on purpose after a rollback, so update or skip it in the same change.

## References

- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `issue-fixer`
- Lock source: [gh-aw-issue-fixer](gh-aw-issue-fixer.md)
- Routing rules: [docs/routing/issue-fixer-routing.md](../routing/issue-fixer-routing.md)
- Upstream source (rollback target): [elastic/ai-github-actions `gh-aw-issue-fixer.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml)
