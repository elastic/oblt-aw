# Workflow: `obs-aw-automerge-deferred.yml`

## Overview

Source file: [.github/workflows/obs-aw-automerge-deferred.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge-deferred.yml)

Deferred merge path for [obs-aw-automerge.yml](obs-aw-automerge.md). Finds open PRs with a **bot-authored** armed comment marker bound to the current head SHA (`<!-- obs-aw-automerge:armed sha=<40-hex> -->`), re-checks author/collection/trigger-label gates from consumer `apm.yml` at the PR base SHA, and merges via the REST API as the Vault app when `shared-token-policy` is set (same resolved `merge-method` as the PR path).

**Single wake-up:** the frequent schedule client `trigger-obs-aw-schedule-frequent.yml` (`schedule-profile: frequent` on `obs-aw-event-schedule.yml`; cron every 15 minutes + `workflow_dispatch`). It does **not** listen to Buildkite `status` success, `check_run`, or `check_suite` (those multiply CI cost). GitHub’s merge API still enforces **all** required checks on each attempt.

## Prerequisites

- Client `trigger-obs-aw-schedule-frequent.yml` must be installed (distribution).
- Prelude allows registry id `obs:automerge` (same Control Plane dashboard gate as the PR automerge path).
- The PR was previously armed by `obs-aw-automerge.yml` after approve.

## Usage

Jobs:

- `discover`: paginate open PRs, keep those with an armed marker **and** an effective trigger label from each PR’s **base SHA** `apm.yml` policy (cached by SHA), skip candidates whose `allowed-days-of-week` excludes today’s UTC weekday, then take a rotating matrix batch (default 100). Opted-out armed PRs are dropped before the cap. No-op when none match.
- `merge` (matrix per candidate): `validateAutomergePr.ts` (including UTC weekday and merge-method resolve), collection gate, then Vault (or `GITHUB_TOKEN`) REST merge via `gh api` pinned to head SHA after a live weekday recheck. Soft-succeed only for explicit pending-check, weekday deferral, or already-merged responses; generic `not mergeable` and other failures fail that matrix cell.

## Configuration

| Job | Permissions |
|-----|-------------|
| Workflow (default) | `contents: read` |
| `discover` | `contents: read`, `pull-requests: read` |
| `merge` | `actions: read`, `contents: write`, `pull-requests: write`, `id-token: write` |

## References

- [Automerge routing](../routing/automerge-routing.md)
- [obs-aw-automerge.md](obs-aw-automerge.md)
- [Client templates](obs-aw-client-template.md)
