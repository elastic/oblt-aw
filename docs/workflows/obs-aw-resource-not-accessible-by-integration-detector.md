# Workflow: `obs-aw-resource-not-accessible-by-integration-detector.yml`

## Overview

Source file: [.github/workflows/obs-aw-resource-not-accessible-by-integration-detector.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-resource-not-accessible-by-integration-detector.yml)

This reusable workflow detects `Resource not accessible by integration` occurrences in workflow logs and creates issue output through the log-searching-agent workflow. It discovers all workflows in the repository and runs the agent per workflow via a matrix strategy.

When the agent creates an issue for findings, its instructions require adding the label `oblt-aw/detector/res-not-accessible-by-integration` so ingress can route the issue to the triage workflow.

## Prerequisites

- Triggered via `workflow_call`.
- Nested lock uses optional `GH_AW_GITHUB_TOKEN` / MCP secrets only (same pattern as other in-repo agentic locks). Copilot runs with `github.token`; no repository `COPILOT_GITHUB_TOKEN` secret is required.

## Usage

The workflow uses three jobs:

1. **discover** — Lists all workflow numeric IDs via the GitHub API (avoids 404 when the API expects exact workflow file names).
2. **resolve-apm-assets** — Resolves agentic assets / additional instructions for the nested agent (via `aw-resolve-agentic-assets.yml`).
3. **search** — Matrix job that calls the in-repo `gh-aw-log-searching-agent.lock.yml` per workflow:
   - [`./.github/workflows/gh-aw-log-searching-agent.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-log-searching-agent.lock.yml) (source: [gh-aw-log-searching-agent.md](gh-aw-log-searching-agent.md))

The detector is invoked by ingress only on scheduled runs (`github.event_name == schedule`). Ingress `workflow_dispatch` does not route this detector job.

Configured parameters:

- **Lookback**: 1 day (aligned with daily schedule trigger)
- **Search term**: `Resource not accessible by integration`
- **Conclusion filter**: `any` (success, failure, cancelled)
- **Issue title prefix**: `[oblt-aw][resource-not-accessible-by-integration]`

## Configuration

Permissions:

- `actions: read`
- `contents: read`
- `copilot-requests: write`
- `id-token: write`
- `issues: write`
- `pull-requests: read`

The `pull-requests: read` scope is required on both the reusable detector workflow and caller paths (for example `obs-aw-event-schedule.yml`) that invoke it. The `search` job also grants `id-token: write` because the in-repo lock (gh-aw v1.3.x) declares it on its activation and conclusion jobs; `obs-aw-event-schedule.yml` already grants it to the detector.

## API / Interface

`workflow_call` contract:


## Cutover and rollback

**Cutover:** the `search` job uses relative `./.github/workflows/gh-aw-log-searching-agent.lock.yml` (inherits the caller pin) instead of `elastic/ai-github-actions/...@main`. The `with:` inputs, schedule routing, and Control Plane dashboard id are unchanged. Model, failure reporting, and trusted users now come from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md), so failed runs no longer open `[aw]` tracking issues and `noop` does not report as an issue.

**Rollback:** point the `search` job back at the previous upstream lock:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-log-searching-agent.lock.yml@main
```

The detector passes no inputs that the in-repo lock removed (`allowed-bot-users`, `messages-footer`, `setup-commands`), so no other wrapper change is needed. Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

## References

- Log searching agent source: [gh-aw-log-searching-agent.md](gh-aw-log-searching-agent.md)
- Log-searching-agent proposal: [elastic/ai-github-actions#548](https://github.com/elastic/ai-github-actions/pull/548#issuecomment-3997493806)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-log-searching-agent.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-log-searching-agent.lock.yml)
- Routing rules: [docs/routing/resource-not-accessible-by-integration-routing.md](../routing/resource-not-accessible-by-integration-routing.md)
