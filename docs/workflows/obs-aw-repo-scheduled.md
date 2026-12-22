# Workflow: `obs-aw-repo-scheduled.yml`

## Overview

Source file: [.github/workflows/obs-aw-repo-scheduled.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-repo-scheduled.yml)

Generic scheduled agentic workflow for **consumer-defined** automations. The framework owns compilation, the lock file, schedule lanes, and capability wiring. Consumers declare automations in `apm.yml`, point each entry at an instruction Markdown file (or inline Markdown), and enable the Control Plane dashboard checkbox `obs:repo-scheduled`.

Discovery checks out control-plane scripts at `job.workflow_sha` (the called reusable’s commit), so a consumer `@v0` / pin / rollback stays aligned with promote. Do not use `github.workflow_sha` here — that is the consumer caller commit.

User journeys (enable, declare, Buildkite triage, fail-closed, migrate): [Run your own scheduled automations](../user-guide/run-scheduled-automations.md).

## Prerequisites

- Repository registered and schedule clients installed ([Onboard a repository](../user-guide/onboard-a-repository.md)).
- Control Plane dashboard checkbox **Repo Scheduled** enabled ([Enable or disable an agentic workflow](../user-guide/enable-a-new-workflow.md)).
- At least one entry under `x-oblt-aw.obs.workflows.repo-scheduled.automations` whose `schedule-profiles` includes the wake lane.
- For `capabilities: [buildkite-logs]`: repository secret `BUILDKITE_LOGS_API_TOKEN` (same name as the status detective).

## Consumer declaration (`apm.yml`)

Declare automations under the Observability workflow block. Each entry needs either `instructions-file` or inline `instructions` (not both). Set `schedule-profiles` (and optional `id` / `capabilities`) on the APM entry and/or in instruction frontmatter. When both set a field, the APM value wins.

**Recommended path** for instruction files: `.github/oblt-aw/scheduled/<name>.md`. Other repo-relative paths still work.

```yaml
x-oblt-aw:
  version: 1
  obs:
    fragments:
      build-triage-skill: .apm/skills/build-triage/SKILL.md
    common: {}
    workflows:
      repo-scheduled:
        # Optional: shared additional-instructions for every automation on this wake.
        # Prefer automations[].additional-instructions-fragments for skill text that
        # belongs to one automation only.
        automations:
          - id: build-error-triage
            instructions-file: .github/oblt-aw/scheduled/build-error-triage.md
            additional-instructions-fragments:
              - build-triage-skill
            schedule-profiles: [weekly]
            capabilities: [buildkite-logs]
```

Instruction file (body is required; frontmatter is optional when profiles live in APM):

```markdown
---
# Optional when schedule-profiles / capabilities / id are set in apm.yml
schedule-profiles: [weekly]
capabilities:
  - buildkite-logs
---

Detect Buildkite build errors over the last 7 days…
```

Inline form (requires `id`; same schedule/capability rules):

```yaml
repo-scheduled:
  automations:
    - id: weekly-nudge
      schedule-profiles: [weekly]
      instructions: |
        Scan open PRs older than 14 days and comment a short nudge when idle.
```

| Field | Where | Required | Meaning |
|-------|-------|----------|---------|
| `instructions-file` | APM only | one of file/inline | Repo-relative Markdown path (prefer `.github/oblt-aw/scheduled/`) |
| `instructions` | APM only | one of file/inline | Inline Markdown body (optional frontmatter); requires `id` |
| `schedule-profiles` | APM and/or frontmatter | yes (one place) | One or more of `daily`, `frequent`, `weekly` |
| `capabilities` | APM and/or frontmatter | no | Allowlisted ids (today: `buildkite-logs`) |
| `additional-instructions-fragments` | APM automation entry | no | Ordered ids from `obs.fragments`; appended to this automation's `additional-instructions` only |
| `id` | APM and/or frontmatter | for inline; else optional | Defaults to the instruction file stem when using a file |

Do **not** add consumer cron workflows, GH-AW sources, or lock files for this feature. Discovery does not glob a fixed directory; only APM-listed automations run.

## Schedule lanes

| Profile | Client trigger | Typical cron |
|---------|----------------|--------------|
| `daily` | `trigger-obs-aw-schedule-daily.yml` | `0 6 * * *` |
| `frequent` | `trigger-obs-aw-schedule-frequent.yml` | `*/15 * * * *` |
| `weekly` | `trigger-obs-aw-schedule-weekly.yml` | `0 6 * * 1` (Monday) |

On each wake, discovery keeps only automations whose effective `schedule-profiles` include that profile.

## Capabilities

| Id | Secret (consumer name) | Framework wiring |
|----|------------------------|------------------|
| `buildkite-logs` | `BUILDKITE_LOGS_API_TOKEN` → `BUILDKITE_API_TOKEN` | Buildkite MCP in `gh-aw-repo-scheduled` |

Secrets are **optional** on the schedule call chain. If an automation lists a capability and the secret is missing, discovery fails closed for that wake.

## Ownership

| Concern | Owner |
|---------|--------|
| Control Plane enablement | Dashboard checkbox `obs:repo-scheduled` |
| Cron / lanes | Framework client templates |
| MCP / secret maps for allowlisted capabilities | Framework |
| Which automations run | Consumer `apm.yml` automations list |
| What the agent does | Consumer instruction files or inline `instructions` |

## Safe outputs and permissions

Non-destructive safe-outputs on the generic AW: `create-issue`, `add-comment`, `add-labels`, plus system `noop` / `missing-*` / `report-incomplete` (issue creation off for those). Job permissions stay read-heavy with `issues: write` and `pull-requests: write` for comments/labels, plus `id-token: write` for gh-aw v1.3.x lock activation/OIDC; no `contents: write`.

## Migration notes (golang-crossbuild-style AWs)

Step-by-step user journey: [Migrate off a consumer-owned scheduled AW](../user-guide/repo-scheduled-user-journeys.md#migrate-off-a-consumer-owned-scheduled-aw). Pilot: `elastic/golang-crossbuild` `debug-build-report` ([#2573](https://github.com/elastic/oblt-aw/issues/2573)).

1. Enable **Repo Scheduled** on the Control Plane dashboard.
2. Add an `apm.yml` automation with `instructions-file` under `.github/oblt-aw/scheduled/` (or inline `instructions` plus `id`), `schedule-profiles: [weekly]`, and `capabilities: [buildkite-logs]`; move prompt/skill text into the instruction body.
3. Keep provisioning `BUILDKITE_LOGS_API_TOKEN`.
4. Remove the consumer-owned `debug-build-report.md` / lock / local cron once the framework path is verified.

## E2E

Live production-path validation lives under [repo-scheduled-e2e](../testing/repo-scheduled-e2e.md). Manual `workflow_dispatch` via [`.github/workflows/e2e-repo-scheduled.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-repo-scheduled.yml); not a default PR required gate. Framework-only `e2e-trigger-obs-aw-schedule.yml` input `e2e-repo-scheduled-mode` scopes discovery to the checked-in bait under `.github/ai/scheduled/e2e-repo-scheduled-bait.md` (injected when `apm.yml` does not list it; the control plane does not keep a permanent root `apm.yml` for that bait). Injected bait still goes through the same capability-secret gate as APM-listed automations.

## References

- User journeys: [Run your own scheduled automations](../user-guide/run-scheduled-automations.md)
- Routing: [docs/routing/repo-scheduled-routing.md](../routing/repo-scheduled-routing.md)
- Schedule orchestrator: [obs-aw-event-schedule.md](obs-aw-event-schedule.md)
- Client templates: [obs-aw-client-template.md](obs-aw-client-template.md)
- Issue: [#2197](https://github.com/elastic/oblt-aw/issues/2197)
