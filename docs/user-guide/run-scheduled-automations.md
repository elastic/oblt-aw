# Run your own scheduled automations

## Overview

Use **Repo Scheduled** (`obs:repo-scheduled`) when you want a cron-driven agent in your repository, but you do not want to own GH-AW compilation, lock files, or schedule client YAML.

You write the automation as instruction Markdown (and optional allowlisted capabilities). The **framework** owns the generic agentic workflow, schedule lanes (`daily` / `frequent` / `weekly`), lock compilation, and capability wiring such as Buildkite logs. The **control plane** (Control Plane dashboard and prelude) only enables or gates whether Repo Scheduled runs for the repository.

This guide is the short how-to for consumer-defined cron agents under [Customize in your repository (BYO)](index.md#customize-in-your-repository-byo). Step-by-step walkthroughs: [Repo Scheduled user journeys](repo-scheduled-user-journeys.md) (also listed under [User journeys](index.md#user-journeys)). For shared `apm.yml` assets on shipped workflows, see [Define local AI assets](local-ai-assets.md). Contract detail lives in [Repo Scheduled](../workflows/obs-aw-repo-scheduled.md) ([#2197](https://github.com/elastic/oblt-aw/issues/2197)).

```mermaid
flowchart TD
  A[Enable obs:repo-scheduled on Control Plane dashboard] --> B[Commit apm.yml automations]
  B --> C[Add instruction Markdown or inline instructions]
  C --> D[Optional: secrets for allowlisted capabilities]
  D --> E[Wait for matching schedule lane]
  E --> F{Discovery finds automation for this lane?}
  F -->|no| Z[Route skips / no agent leaf]
  F -->|yes| G[Agent runs with your instructions]
  G --> H[Safe outputs: issue / comment / labels]
```

## Prerequisites

- The repository is registered and Observability schedule clients are installed (`trigger-obs-aw-schedule-daily.yml`, `trigger-obs-aw-schedule-frequent.yml`, `trigger-obs-aw-schedule-weekly.yml`). See [Onboard a repository](onboard-a-repository.md).
- **Repo Scheduled** (`obs:repo-scheduled`) is checked on the Control Plane dashboard. See [Enable or disable an agentic workflow](enable-a-new-workflow.md).
- You know which lane you need: `daily`, `frequent`, or `weekly` (see [Schedule lanes](#schedule-lanes)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Dashboard enablement (`obs:repo-scheduled`) | You via Control Plane dashboard (control plane) |
| Cron clients and lanes | Framework |
| Lock file / AW compilation | Framework |
| Which automations run | Your `apm.yml` `automations` list |
| What the agent does | Your instruction files or inline `instructions` |
| Optional Buildkite MCP (`buildkite-logs`) | Framework wiring + your `BUILDKITE_LOGS_API_TOKEN` secret |

## Schedule lanes

| Profile | Client trigger | Typical cron (UTC) | Use when |
|---------|----------------|--------------------|----------|
| `daily` | `trigger-obs-aw-schedule-daily.yml` | `0 6 * * *` | Once-per-day audits or summaries |
| `frequent` | `trigger-obs-aw-schedule-frequent.yml` | `*/15 * * * *` | Short-interval checks (use sparingly) |
| `weekly` | `trigger-obs-aw-schedule-weekly.yml` | `0 6 * * 1` | Weekly triage (for example build-error reports) |

List one or more profiles per automation. On each wake, only automations whose effective profiles include that lane run.

## Instructions and capabilities

Repo Scheduled still calls [resolve agentic assets](../workflows/aw-resolve-agentic-assets.md) before the agent leaf. For this route:

- Put the full agent brief in the instruction Markdown or inline `instructions` (this is what the scheduled agent receives).
- Set optional `capabilities` only from the allowlist below when you need framework-wired tools and secrets.
- Use `obs.common` / other `workflows.<id>` blocks for shared setup or instructions on **other** agentic workflows; `workflows.repo-scheduled` is the override block for this route and holds the `automations` list.

Do **not** rely on top-level `dependencies.apm` for Repo Scheduled behavior. That install runs in the resolve job; the scheduled agent gets the resolved instruction text, not the installed package files or MCP config from those packages. For skills-style guidance on this route, put it in the instruction body. Broader APM package use on other workflows: [Define local AI assets](local-ai-assets.md).

### Capabilities

Only these ids are allowed. Omit `capabilities` when the agent only needs the instruction text and default safe outputs.

| Capability | Meaning | Secret |
|------------|---------|--------|
| `buildkite-logs` | Wires Buildkite MCP so the agent can read Buildkite logs | `BUILDKITE_LOGS_API_TOKEN` — required when this capability is listed; missing secret fails the wake closed |

Framework wiring detail: [Repo Scheduled → Capabilities](../workflows/obs-aw-repo-scheduled.md#capabilities).

## Example use cases (instruction content)

These are examples of what you put in the instruction body. The framework does not ship separate routes per use case; one generic AW runs whatever you declare.

| Use case | Typical lane | Typical capability |
|----------|--------------|--------------------|
| Buildkite build-error detect and triage | `weekly` | `buildkite-logs` |
| Build execution summary over a lookback window | `daily` or `weekly` | `buildkite-logs` when logs are required |
| Flaky-test detection notes or issue filing | `daily` or `weekly` | none, unless you need Buildkite MCP |

## What not to do

- Do **not** add consumer cron workflows, GH-AW sources, or lock files for Repo Scheduled.
- Do **not** rely on directory globbing; only automations listed under `x-oblt-aw.obs.workflows.repo-scheduled.automations` run.
- Do **not** expect `contents: write` or PR creation from this generic AW’s safe outputs.

## References

- [Define local AI assets](local-ai-assets.md) — `apm.yml` for other consumer customizations
- [Enable or disable an agentic workflow](enable-a-new-workflow.md) — Control Plane dashboard
- [Example consumer `apm.yml`](https://raw.githubusercontent.com/elastic/oblt-aw/main/docs/examples/consumer-apm.yml.example)
- [Repo Scheduled routing](../routing/repo-scheduled-routing.md) — client → orchestrator → route gates
- [Repo Scheduled workflow](../workflows/obs-aw-repo-scheduled.md) — fields, capabilities, ownership, migration notes
- [Repo Scheduled user journeys](repo-scheduled-user-journeys.md) — step-by-step walkthroughs
- [User journeys](index.md#user-journeys) — catalog grouped by feature
- Feature: [#2197](https://github.com/elastic/oblt-aw/issues/2197)
