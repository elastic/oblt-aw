# Workflow: Client templates `trigger-obs-aw-*.yml`

## Overview

**Source of truth (edit here only):** [.github/remote-workflow-template/obs/.github/workflows/](https://github.com/elastic/oblt-aw/tree/main/.github/remote-workflow-template/obs/.github/workflows)

## Event-scoped client model

Client templates are grouped by **GitHub event family** so co-triggered routes share one Control Plane dashboard read and one allow-list load per workflow run. Each event-scoped client calls an orchestrator reusable (`obs-aw-event-*.yml`) that runs [aw-prelude.yml](aw-prelude.md) once, then fans out to per-route `obs-aw-*` workflows.

```yaml
uses: elastic/oblt-aw/.github/workflows/obs-aw-event-pull-request.yml@main
```

Template source stays `@main`. Distribute substitutes `@v0` (or the current `tags.current` major) for `pin-class: production` installs after the first promote; `development` installs keep `@main` (see [release-model](../operations/release-model.md)). Do not let Renovate pin-digest or bump these `uses:` lines — when Renovate is enabled in a consumer, ignore `.github/workflows/trigger-*-aw-*.yml` (see [Registering resources — step 5b](../onboarding/registering-a-repository.md#steps)).

Per-route Control Plane dashboard gating uses the required `shared-proceed` input (and related shared allow-list fields) passed from [aw-prelude.yml](aw-prelude.md) via each `obs-aw-event-*` orchestrator.

### Architecture

```mermaid
flowchart TB
  subgraph Consumer["Consumer .github/workflows/"]
    EVT["GitHub event"]
    C_PR["trigger-obs-aw-pull-request.yml\non: pull_request"]
    C_ISS["trigger-obs-aw-issues.yml\non: issues, workflow_dispatch"]
    C_COM["trigger-obs-aw-issue-comment.yml\non: issue_comment"]
    C_SCH["trigger-obs-aw-schedule-daily.yml\ntrigger-obs-aw-schedule-frequent.yml\ntrigger-obs-aw-schedule-weekly.yml\ntrigger-obs-aw-status.yml\ntrigger-obs-aw-workflow-run.yml"]
    DASH["Issue: [oblt-aw] Control Plane Dashboard"]
    EVT --> C_PR
    EVT --> C_ISS
    EVT --> C_COM
    EVT -.->|on: no match| C_SCH
  end

  subgraph OBLT["elastic/oblt-aw"]
    ORCH["obs-aw-event-* orchestrator"]
    CTX["aw-prelude"]
    R["obs-aw-* route"]
    AG["Agent steps"]
    LOCK["Upstream gh-aw lock"]
    ORCH --> CTX
    ORCH --> R
    R --> AG --> LOCK
  end

  DASH -.->|checkboxes| CTX
  C_PR --> ORCH
  C_ISS --> ORCH
  C_COM --> ORCH
  C_SCH --> ORCH
```

Full platform view (distribution, Control Plane dashboard sync, before/after ingress): [architecture overview — split-trigger diagrams](../architecture/overview.md#split-trigger-vs-monolithic-ingress).

### Template index

| Client template | Triggers | Reusable workflow |
|-----------------|----------|-------------------|
| `trigger-obs-aw-pull-request.yml` | `pull_request` (opened, synchronize, reopened, labeled, ready_for_review) | `obs-aw-event-pull-request.yml` → automerge, dependency-review, pr-risk-classifier |
| `trigger-obs-aw-issues.yml` | `issues` (opened, labeled, edited), `workflow_dispatch` | `obs-aw-event-issues.yml` → dashboard-audit (edited + `oblt-aw/dashboard`), issue-triage, duplicate-issue-detector, security superseder/triage/fixer, resource triage/fixer |
| `trigger-obs-aw-issue-comment.yml` | `issue_comment` created | `obs-aw-event-issue-comment.yml` → dashboard-audit-reason (`oblt-aw/dashboard`), issue-fixer, mention-in-issue |
| `trigger-obs-aw-schedule-daily.yml` | `schedule` (daily 06:00 UTC), `workflow_dispatch` | `obs-aw-event-schedule.yml` (`schedule-profile: daily`) → agent-suggestions, autodoc, security category detectors, resource-not-accessible detector, repo-scheduled |
| `trigger-obs-aw-schedule-frequent.yml` | `schedule` (every 15 minutes), `workflow_dispatch` | `obs-aw-event-schedule.yml` (`schedule-profile: frequent`) → automerge-deferred, repo-scheduled |
| `trigger-obs-aw-schedule-weekly.yml` | `schedule` (Monday 06:00 UTC), `workflow_dispatch` | `obs-aw-event-schedule.yml` (`schedule-profile: weekly`) → repo-scheduled |
| `trigger-obs-aw-status.yml` | `status` (Buildkite failure → ESTC) | `obs-aw-event-status.yml` → estc-pr-buildkite-detective |
| `trigger-obs-aw-workflow-run.yml` | `workflow_run` completed for names in `pr-actions-detective-workflows` (installed only when that allowlist is non-empty); job `if` requires failure + associated PRs | `obs-aw-event-workflow-run.yml` → pr-actions-detective |

Route-specific conditions (labels, `/ai` comment prefix, allow-listed PR authors, and so on) are enforced inside each `obs-aw-*` reusable workflow after prelude gating.

### PR Actions Detective allowlist

`trigger-obs-aw-workflow-run.yml` is **not** byte-copied for every consumer. Distribute installs it only when the repository’s `pr-actions-detective-workflows` list in [config/obs/active-repositories.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/active-repositories.json) is non-empty, and renders those GitHub Actions workflow **`name:`** values into `on.workflow_run.workflows`. See [distribute-client-workflow](../operations/distribute-client-workflow.md). Enable the Control Plane dashboard checkbox only after the allowlist is set for that repository.

## Configuration

Top-level permissions on every client template:

- `contents: read`

Framework `obs-aw-*` workflows declare permissions on **each job** (workflow root is `contents: read` only). Jobs that call `gh-aw-*.lock.yml` should match the upstream lock workflow permissions.

Job-level permissions on the client entrypoint job (for example `run-obs-aw-pull-request`) must be at least as permissive as the union of all route jobs in the called event orchestrator (see table below). GitHub validates that ceiling against **every** declared callee job, including jobs skipped by `if:` (for example daily-only routes when `schedule-profile` is `frequent`). CI enforces this via `scripts/validate_aw_workflow_permissions.py`, which scans this template tree.

| Client template | Entrypoint job id | Job permissions (union of callee jobs) |
|-----------------|-------------------|----------------------------------------|
| `trigger-obs-aw-pull-request.yml` | `run-obs-aw-pull-request` | `actions: read`, `contents: write`, `copilot-requests: write`, `discussions: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-issues.yml` | `run-obs-aw-issues` | `actions: read`, `contents: write`, `copilot-requests: write`, `discussions: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-issue-comment.yml` | `run-obs-aw-issue-comment` | `actions: read`, `contents: write`, `copilot-requests: write`, `discussions: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-schedule-daily.yml` | `run-obs-aw-schedule-daily` | `actions: read`, `contents: write`, `copilot-requests: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-schedule-frequent.yml` | `run-obs-aw-schedule-frequent` | `actions: read`, `contents: write`, `copilot-requests: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-schedule-weekly.yml` | `run-obs-aw-schedule-weekly` | `actions: read`, `contents: write`, `copilot-requests: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-status.yml` | `run-obs-aw-status` | `actions: read`, `contents: read`, `copilot-requests: write`, `id-token: write`, `issues: write`, `pull-requests: write` |
| `trigger-obs-aw-workflow-run.yml` | `run-obs-aw-workflow-run` | `actions: read`, `contents: read`, `copilot-requests: write`, `id-token: write`, `issues: write`, `pull-requests: write` |

### Secrets

| Secret | Templates |
|--------|-----------|
| `BUILDKITE_LOGS_API_TOKEN` → `BUILDKITE_API_TOKEN` | `trigger-obs-aw-status.yml`; schedule daily/frequent/weekly (optional, for `obs:repo-scheduled` `buildkite-logs`) |
| `BUILDKITE_LOGS_API_TOKEN` (optional, same name) | `trigger-obs-aw-issues.yml` → dashboard audit activation requirements for `estc-pr-buildkite-detective` |

Consumer-facing names for onboarding come from each workflow doc’s **Prerequisites** (with **API / Interface** as wrapper-contract fallback), not this table. See [Consumer secrets discovery](../onboarding/registering-a-repository.md#consumer-secrets-discovery) and [obs-aw-estc-pr-buildkite-detective](obs-aw-estc-pr-buildkite-detective.md).

## Migration from `trigger-oblt-aw-*` client templates

1. Merge distribution PRs that replace `trigger-oblt-aw-*.yml` with `trigger-obs-aw-*.yml` (same event-scoped set: pull-request, issues, issue-comment, schedule-daily, schedule-frequent, schedule-weekly, status, workflow-run).
2. Distribution removes client paths that are no longer in the template tree (including retired `trigger-oblt-aw-*.yml`).
3. Update Backstage `workflow_ref` / token policies to `elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*` (ref wildcard required for backport branches).

## Migration from monolithic entrypoint

1. Merge distribution PRs that add event-scoped `trigger-obs-aw-*.yml` files.
2. Delete `.github/workflows/oblt-aw.yml` and stop calling `oblt-aw-ingress` in the consumer repository. Remove any legacy per-workflow client files named `oblt-aw-*.yml`, `trigger-oblt-aw-*.yml`, or `trg-oblt-aw-*.yml`; distribution drops paths that are no longer in the template tree.
3. Update Backstage `workflow_ref` / token policies to `elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*`.

## References

- [docs/operations/distribute-client-workflow.md](../operations/distribute-client-workflow.md)
- [aw-prelude.md](aw-prelude.md)
