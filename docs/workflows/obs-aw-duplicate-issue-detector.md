# Workflow: `obs-aw-duplicate-issue-detector.yml`

## Overview

Source file: [.github/workflows/obs-aw-duplicate-issue-detector.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-duplicate-issue-detector.yml)

Reusable wrapper that calls the in-repo Observability-owned duplicate-issue-detector lock. The client template `trigger-obs-aw-duplicate-issue-detector.yml` calls this workflow on `issues` `opened` or `workflow_dispatch` when prelude allows `obs:duplicate-issue-detector`.

## Prerequisites

- Triggered via `workflow_call` from `trigger-obs-aw-duplicate-issue-detector.yml` client templates.

## Usage

Ingress routes here when:

- `github.event_name == 'issues'` and `github.event.action == 'opened'` (and the issue is **not** an onboard-repository issue: title does not start with `[onboard]` and label `oblt-aw/onboard/repository` is absent), or `github.event_name == 'workflow_dispatch'`, and
- Control Plane dashboard gate passes for registry id `duplicate-issue-detector` (`enabled-workflows` contains `obs:duplicate-issue-detector`).

Onboard-repository issues are skipped (title and/or label) so [`gh-aw-onboard-repository`](gh-aw-onboard-repository.md) remains the exclusive automation for that path.

The job `duplicate-issue-detector` calls:

- [`./.github/workflows/gh-aw-duplicate-issue-detector.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-duplicate-issue-detector.lock.yml) (relative; inherits the caller pin)

Agent instructions live in the in-repo source [`.github/workflows/gh-aw-duplicate-issue-detector.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-duplicate-issue-detector.md). The prompt and prescan step are ported from `elastic/ai-github-actions`. The agent posts at most one `add_comment` with up to three duplicates and three related issues, or calls `noop` when it finds nothing.

## Configuration

Permissions (job-level on the framework reusable; union mirrored on the client trigger):

| Job | Permissions |
|-----|-------------|
| `run-aw-prelude` | `contents: read`, `issues: read` |
| `duplicate-issue-detector` | `actions: read`, `contents: read`, `discussions: write`, `issues: write`, `pull-requests: read`, `copilot-requests: write`, `id-token: write` (matches `gh-aw-duplicate-issue-detector.lock.yml`; gh-aw v1.3.x activation and conclusion jobs need `id-token: write`) |

Inputs forwarded to the lock:

| Input | Source |
|-------|--------|
| `additional-instructions` | `resolve-apm-assets` output `resolved-additional-instructions` |
| `model` | `resolved-inputs-json.model`, falling back to `gpt-5.3-codex` |

The lock keeps `detect-related-issues` (default `"true"`). The wrapper does not set it.

Failure reporting, `min-integrity: approved`, and trusted users (`github-actions[bot]`) come from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md). The lock has no `report-failure-as-issue`, `allowed-bot-users`, or `messages-footer` input. `on.bots` is pinned to `github-actions[bot]` on the source.

## API / Interface

`workflow_call` contract: the `shared-*` inputs from the `obs-aw-event-issues.yml` orchestrator (`shared-proceed` gates both jobs).

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-duplicate-issue-detector.lock.yml` (inherits caller pin) instead of `elastic/ai-github-actions/...@main`. Event routing and the Control Plane dashboard id are unchanged.

The in-repo source does not carry the upstream `engine.version: "1.0.98"` Copilot CLI pin. That pin targets gh-aw v0.92.5; this repository compiles with the version in `.aw-compiler-version`, and no other in-repo primitive pins the CLI.

**Rollback:** point the wrapper job back at the previous upstream lock and restore its inputs:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-duplicate-issue-detector.lock.yml@main
with:
  additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
  report-failure-as-issue: false
```

Drop the `model` input on rollback; the upstream lock declares `model`, but the wrapper did not forward it before this cutover. Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

**Model selection:** default comes from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md). Consumers override with `x-oblt-aw.<org>.….inputs.model` in `apm.yml` (see [Choose a model](../user-guide/local-ai-assets.md#choose-a-model-for-your-workflow)). The wrapper forwards `resolved-inputs-json.model` into the lock.

## References

- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `duplicate-issue-detector`
- In-repo source: [`.github/workflows/gh-aw-duplicate-issue-detector.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-duplicate-issue-detector.md)
- In-repo lock: [`.github/workflows/gh-aw-duplicate-issue-detector.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-duplicate-issue-detector.lock.yml)
- Shared model defaults: [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-duplicate-issue-detector.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-duplicate-issue-detector.lock.yml)
