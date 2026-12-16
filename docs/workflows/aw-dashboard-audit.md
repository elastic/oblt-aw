# Workflow: `aw-dashboard-audit.yml`

## Overview

Source file: [.github/workflows/aw-dashboard-audit.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-dashboard-audit.yml)

Shared (org-agnostic) reusable workflow that audits Control Plane dashboard checkbox enable/disable changes as **comments on the same Control Plane dashboard issue**. It is not gated by [aw-prelude](aw-prelude.md) or Control Plane dashboard checkboxes, so auditing still runs when workflows are disabled.

Related issue: [elastic/observability-robots#4899](https://github.com/elastic/observability-robots/issues/4899)

### Jobs (Actions UI)

| Job id | Role |
|--------|------|
| `audit-dashboard` | Diffs checkbox state and posts or updates audit comments |

## Contract

### Inputs

| Input | Type | Purpose |
|-------|------|---------|
| `mode` | string | `checkbox-delta` (issues `edited`) or `record-reason` (issue_comment `created`) |

### Behavior

| Mode | Trigger (via org event orchestrators) | Action |
|------|----------------------------------------|--------|
| `checkbox-delta` | `issues` `edited` on label `oblt-aw/dashboard` | Diff `changes.body.from` vs current body; post one audit comment per changed compound id; evaluate activation requirements on newly checked workflows |
| `record-reason` | `issue_comment` `created` on the Control Plane dashboard issue | Attach the human reply as the deactivation reason on an awaiting audit comment |

**Activation:** audit comment with when / what / who. No `@elastic/observablt-ci` mention.

**Activation requirements (secrets):** When a checkbox is newly checked, the audit job loads `activation_requirements.required_secrets` from the workflow registry (including `config/common/services.json`). Callers (obs, docs, and security issues orchestrators) pass optional `workflow_call` secrets (today `BUILDKITE_LOGS_API_TOKEN` for ESTC); the job exports each as an env var. Empty means the repository does not have that secret. Missing required secrets are unchecked on the **latest** issue body (so concurrent checkbox edits are kept), that body is saved **before** audit comments are posted, and a complete audit comment (`source=requirements`) explains the gap. Checking the box again re-runs the same gate. Org-only secrets are not visible unless also provisioned (or passed) at repository level for this check.

**Deactivation:** audit comment asks for a reason, records when / what / who, and `@mention`s `@elastic/observablt-ci`. Reply on the same issue to fill in the reason. Auto-unchecks from unmet requirements already include a reason and do not ask for a follow-up.

**Automation:** Bot senders are skipped on the user path (including the follow-up `issues.edited` from an auto-uncheck). Sync-driven checkbox resets are audited from [sync-control-plane-dashboard](sync-control-plane-dashboard.md) with a fixed reason (`force-sync-defaults` or `dashboard-sync`).

**Permissions:** The audit job needs `issues: write` (comments and body updates).

### Marker

Audit comments include an HTML marker such as:

```text
<!-- aw:dashboard-audit:status=awaiting-reason entry-id=<uuid> compound-id=<org:workflow> source=user -->
```

## Wiring

| Org | Issues trigger | Issues orchestrator | Issue-comment orchestrator |
|-----|----------------|---------------------|----------------------------|
| obs | `trigger-obs-aw-issues.yml` (`edited`) | `obs-aw-event-issues.yml` → `dashboard-audit` | `obs-aw-event-issue-comment.yml` → `dashboard-audit-reason` |
| docs | `trigger-docs-aw-issues.yml` (`edited`) | `docs-aw-event-issues.yml` → `dashboard-audit` | `docs-aw-event-issue-comment.yml` → `dashboard-audit-reason` (client job gated to Control Plane dashboard `created`; prelude skipped on `created`) |
| security | `trigger-security-aw-issues.yml` (`edited`) | `security-aw-event-issues.yml` → `dashboard-audit` | `security-aw-event-issue-comment.yml` → `dashboard-audit-reason` |

Script: [scripts/dashboard_audit.py](https://github.com/elastic/oblt-aw/blob/main/scripts/dashboard_audit.py)

## References

- [Control Plane dashboard — user instructions](../operations/control-plane-dashboard.md)
- [Enable or disable an agentic workflow](../user-guide/enable-a-new-workflow.md)
- [sync-control-plane-dashboard](sync-control-plane-dashboard.md)
- [Routing README](../routing/index.md)
