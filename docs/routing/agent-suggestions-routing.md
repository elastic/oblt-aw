# Agent Suggestions Routing

## Overview

Client template chain: `trigger-obs-aw-schedule-daily.yml` → `obs-aw-event-schedule.yml` → `obs-aw-agent-suggestions.yml`

Routed workflow source: `.github/workflows/obs-aw-agent-suggestions.yml`

## Usage

`obs-aw-event-schedule.yml` routes to agent suggestions when:

- `github.event_name == 'schedule'`
- The Control Plane dashboard gate allows registry id `agent-suggestions` (see `docs/workflows/aw-prelude.md` — `get-enabled-workflows` / `enabled-workflows`)

The event name is evaluated in the context of the workflow run that invoked the event orchestrator (`workflow_call`).

## Behavior extensions

The in-repo source `gh-aw-agent-suggestions.md` includes rules to:

- call `noop` and avoid issue creation when no net-new recommendations are found
- add label `agentic-workflow` to created report issues
- rely on safe-outputs expiration (`expires: 7d`); do not pass `expires` or custom issue `fields` from agent output
- include detailed analysis and implementation benefits for each recommendation

## Reusable workflow

The wrapper delegates to the Observability-owned lock:

- `./.github/workflows/gh-aw-agent-suggestions.lock.yml` (source: [`.github/workflows/gh-aw-agent-suggestions.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.md))

**Rollback:** point the wrapper back at `elastic/ai-github-actions/.github/workflows/gh-aw-agent-suggestions.lock.yml@main` with the prior `with:` inputs and platform instructions. See [obs-aw-agent-suggestions](../workflows/obs-aw-agent-suggestions.md#cutover-and-rollback).

## References

- `docs/workflows/obs-aw-agent-suggestions.md`
- `docs/workflows/obs-aw-client-template.md`
