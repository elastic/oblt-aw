# Workflow: `obs-aw-issue-triage.yml`

## Overview

Source file: [.github/workflows/obs-aw-issue-triage.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-issue-triage.yml)

Reusable wrapper that calls the in-repo generic issue-triage lock [`gh-aw-issue-triage.lock.yml`](gh-aw-issue-triage.md). The client template `trigger-obs-aw-issue-triage.yml` calls this workflow on `issues` `opened` when prelude allows `obs:issue-triage`.

## Prerequisites

- Triggered via `workflow_call` from `trigger-obs-aw-issue-triage.yml` client templates.

## Usage

Ingress routes here when:

- `github.event_name == 'issues'` and `github.event.action == 'opened'`, and
- the issue is **not** an onboard-repository issue:
  - title does **not** start with `[onboard]` (issue-form default), and
  - label `oblt-aw/onboard/repository` is absent, and
- the issue does **not** carry specialized detector or triage labels:
  - `oblt-aw/detector/security`
  - `oblt-aw/detector/res-not-accessible-by-integration`
  - `oblt-aw/triage/security-*`
  - `oblt-aw/triage/res-not-accessible-by-integration`, and
- Control Plane dashboard gate passes for registry id `issue-triage` (`enabled-workflows` contains `obs:issue-triage`).

Those exclusions keep specialized security and resource-not-accessible triage authoritative when their detector or triage labels are present, and keep repository-onboard issues for [`gh-aw-onboard-repository`](gh-aw-onboard-repository.md) (title gate covers `opened` before the form label event).

The job `issue-triage` calls:

- [`./.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml) (relative path, so it follows the caller's pin)

The agent prompt and safe outputs live in the in-repo source [`gh-aw-issue-triage.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.md). The lock mints an OIDC ephemeral token when `github-token-policy` is non-empty, so label writes re-trigger downstream routes.

## Configuration

Permissions:

- `actions: read`
- `contents: read`
- `discussions: write`
- `issues: write`
- `pull-requests: write`
- `id-token: write`

## API / Interface

The wrapper passes these inputs to the lock:

- `additional-instructions`: resolved framework and consumer instructions from `aw-resolve-agentic-assets`
- `github-token-policy`: `inputs.shared-token-policy`
- `model`: `resolved-inputs-json.model` from `apm.yml`, or `gpt-5.3-codex` when unset

The wrapper does not pass `allowed-bot-users` or `classification-labels` on this generic path. The lock defaults to `github-actions[bot]` for bot actors and applies no labels.

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-issue-triage.lock.yml` instead of `elastic/ai-github-actions/...@main` ([#2648](https://github.com/elastic/oblt-aw/issues/2648)). Event routing and the Control Plane dashboard id are unchanged. The wrapper no longer passes `report-failure-as-issue`, because the in-repo lock turns failure issues off through [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) and does not declare that input.

**Rollback:** point the wrapper job back at the previous upstream lock and restore the failure-reporting override:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-triage.lock.yml@main
with:
  additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
  github-token-policy: ${{ inputs.shared-token-policy }}
  report-failure-as-issue: false
```

The upstream lock also accepts `model`, so the `model` line can stay. Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

## References

- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `issue-triage`
- In-repo source: [gh-aw-issue-triage.md](gh-aw-issue-triage.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml)
- Specialized triage (Resource Not Accessible by Integration): [obs-aw-resource-not-accessible-by-integration-triage.md](obs-aw-resource-not-accessible-by-integration-triage.md)
- Specialized triage (security): [obs-aw-security-triage.md](obs-aw-security-triage.md)
