---
navigation_title: Repo Scheduled user journeys
description: Step-by-step Repo Scheduled walkthroughs — first weekly automation, Buildkite build-error triage, fail-closed paths, and migrating off a consumer-owned scheduled AW.
applies_to: {}
---

# Repo Scheduled user journeys

## Overview

This page is the Repo Scheduled **area** walkthrough catalog for consumer-defined cron agents (`obs:repo-scheduled`).

Short how-to: [Run your own scheduled automations](run-scheduled-automations.md). Contract detail: [Repo Scheduled](../workflows/obs-aw-repo-scheduled.md). The index lists every walkthrough under [User journeys](index.md#user-journeys).

The **framework** owns the generic agentic workflow, schedule lanes, lock compilation, and capability wiring. The **control plane** only enables or gates whether Repo Scheduled runs for the repository.

## Prerequisites

- The repository is registered and Observability schedule clients are installed ([Onboard a repository](onboard-a-repository.md)).
- **Repo Scheduled** (`obs:repo-scheduled`) is checked on the Control Plane dashboard ([Enable or disable an agentic workflow](enable-a-new-workflow.md)).
- You know which lane you need: `daily`, `frequent`, or `weekly` ([Schedule lanes](run-scheduled-automations.md#schedule-lanes)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Dashboard enablement (`obs:repo-scheduled`) | You via Control Plane dashboard (control plane) |
| Cron clients and lanes | Framework |
| Lock file / AW compilation | Framework |
| Which automations run | Your `apm.yml` `automations` list |
| What the agent does | Your instruction files or inline `instructions` |
| Optional Buildkite MCP (`buildkite-logs`) | Framework wiring + your `BUILDKITE_LOGS_API_TOKEN` secret |

## First weekly automation

Goal: one scheduled agent that creates an issue or comments when your instructions say so.

1. **Add root `apm.yml`** — Declare at least one automation under `x-oblt-aw.obs.workflows.repo-scheduled.automations`. Prefer an `instructions-file` under `.github/oblt-aw/scheduled/`. Every org block still needs `common` (it can be empty `{}`).

```yaml
x-oblt-aw:
  version: 1
  obs:
    common: {}
    workflows:
      repo-scheduled:
        automations:
          - id: weekly-nudge
            instructions-file: .github/oblt-aw/scheduled/weekly-nudge.md
            schedule-profiles: [weekly]
```

2. **Write the instruction file** — Put the agent brief in the Markdown body. Frontmatter is optional when `schedule-profiles` (and optional `id` / `capabilities`) are already set in `apm.yml`.

```markdown
---
schedule-profiles: [weekly]
---

Scan open pull requests idle for more than 14 days.
Add a short comment that asks for an update or a close decision.
Do not change repository files.
```

3. **Merge to the default branch** — Discovery reads the consumer checkout for that schedule run.

4. **Wait for the weekly lane** — `trigger-obs-aw-schedule-weekly.yml` (typical cron `0 6 * * 1` UTC). Or ask a maintainer to dispatch the schedule client with the weekly profile when your repo allows `workflow_dispatch`.

5. **Confirm in Actions** — Open the schedule client run in your repository. Expect prelude gating for `obs:repo-scheduled`, a discover step that lists your automation id, then an agent leaf for that id. Safe outputs are non-destructive (`create-issue`, `add-comment`, `add-labels`); there is no `contents: write`.

## Buildkite build-error triage

Goal: weekly triage of Buildkite failures, same pattern as consumer-owned AWs such as golang-crossbuild’s debug-build report, without a local lock file.

1. Complete the [First weekly automation](#first-weekly-automation) steps with `schedule-profiles: [weekly]` and `capabilities: [buildkite-logs]`.

```yaml
obs:
  fragments:
    build-triage-skill: .apm/skills/build-triage/SKILL.md
  workflows:
    repo-scheduled:
      automations:
        - id: build-error-triage
          instructions-file: .github/oblt-aw/scheduled/build-error-triage.md
          additional-instructions-fragments:
            - build-triage-skill
          schedule-profiles: [weekly]
          capabilities: [buildkite-logs]
```

2. **Add the repository secret** `BUILDKITE_LOGS_API_TOKEN` (same name as the status detective). The framework maps it to Buildkite MCP. See [Configure a GitHub secret](../admin-guide/configure-a-github-secret.md).

3. **Split the brief and the skill** — Keep the scheduled Markdown short (pipeline slug, lookback, when to open or skip). Put long diagnosis / issue-format text in `.apm/` (or another Markdown path) and import it with `obs.fragments` + `automations[].additional-instructions-fragments` so it does not apply to every other automation on the same wake. Workflow-level `additional-instructions-fragments` on `repo-scheduled` still works for guidance shared by every automation.

4. **If discovery fails closed** — An automation that lists `buildkite-logs` without the secret present fails that wake. Fix the secret, then wait for the next weekly run.

Copy-paste example: [consumer-apm.yml.example](https://raw.githubusercontent.com/elastic/oblt-aw/main/docs/examples/consumer-apm.yml.example). Full field table: [Repo Scheduled](../workflows/obs-aw-repo-scheduled.md).

## Nothing should run (fail-closed)

Use these checks when you expect silence:

| Situation | Expected result |
|-----------|-----------------|
| **Repo Scheduled** unchecked (or no dashboard) | Schedule route does not proceed for `obs:repo-scheduled` |
| No `automations` entry, or none whose `schedule-profiles` include the wake lane | Discovery finds no work; no agent leaf for your automation |
| `buildkite-logs` listed but `BUILDKITE_LOGS_API_TOKEN` missing | Discovery fails closed for that wake |
| Instruction only on a feature branch, schedule checks out default | Automation not seen until merged (or until the run uses that ref) |

Uncheck the dashboard box to stop all consumer-defined scheduled automations for the repository. To pause one automation only, **remove that entire entry** from `x-oblt-aw.obs.workflows.repo-scheduled.automations` in `apm.yml`. Clearing or retargeting `schedule-profiles` alone is not enough when the same profiles still exist in the instruction frontmatter (or when you only switch to another lane you still want to avoid).

## Migrate off a consumer-owned scheduled AW

If the repository already runs a local GH-AW (source `.md`, generated `.lock.yml`, compiler pin, and its own `schedule` trigger):

1. Enable **Repo Scheduled** and add an `apm.yml` automation that points at your prompt text via `instructions-file` (any repo-relative path; `.github/oblt-aw/scheduled/` is recommended) or inline `instructions` with an `id`.
2. Keep the same lane and secrets (for Buildkite triage: `weekly` + `BUILDKITE_LOGS_API_TOKEN`).
3. Prove one green framework path (schedule or `workflow_dispatch`).
4. Remove the consumer lock, local cron workflow, and compile-check plumbing for that AW so you do not double-run.

Pilot reference: `elastic/golang-crossbuild` moves `debug-build-report` onto this path ([oblt-aw#2573](https://github.com/elastic/oblt-aw/issues/2573)). Keep any other consumer-owned AWs (and their compile gate) if they are still in use.

## Related

- [Define local AI assets](local-ai-assets.md) — `apm.yml` for other consumer customizations
- [Enable or disable an agentic workflow](enable-a-new-workflow.md) — Control Plane dashboard
- [Example consumer `apm.yml`](https://raw.githubusercontent.com/elastic/oblt-aw/main/docs/examples/consumer-apm.yml.example)
- [Repo Scheduled routing](../routing/repo-scheduled-routing.md) — client → orchestrator → route gates
- [Repo Scheduled workflow](../workflows/obs-aw-repo-scheduled.md) — fields, capabilities, ownership, migration notes
- [Run your own scheduled automations](run-scheduled-automations.md) — short how-to
- [User journeys](index.md#user-journeys) — full catalog grouped by feature
