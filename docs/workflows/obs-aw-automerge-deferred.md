# Workflow: `obs-aw-automerge-deferred.yml`

## Overview

Source file: [.github/workflows/obs-aw-automerge-deferred.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge-deferred.yml)

Trusted schedule completion for [obs-aw-automerge.yml](obs-aw-automerge.md) on the frequent profile. Discover builds a matrix of:

- **Armed same-repo PRs** — bot-authored armed marker for the current head (`<!-- obs-aw-automerge:armed sha=<40-hex> -->`); approve already ran on `pull_request`.
- **Policy-eligible fork PRs** — open, non-draft forks when base-SHA `apm.yml` has `forks.mode: author-association`, an effective trigger label, and an allowed UTC weekday. The schedule job mints Vault (OIDC works here), re-validates (including private-org `MEMBER`), submits APPROVE as Vault, then squash-merges. Fork `pull_request` cannot mint OIDC, so this lane is the supported MEMBER fork approve/merge path ([#2716](https://github.com/elastic/oblt-aw/issues/2716), [#2728](https://github.com/elastic/oblt-aw/issues/2728)).

**Single wake-up:** the frequent schedule client `trigger-obs-aw-schedule-frequent.yml` (`schedule-profile: frequent` on `obs-aw-event-schedule.yml`; cron every 15 minutes + `workflow_dispatch`). It does **not** listen to Buildkite `status` success, `check_run`, or `check_suite` (those multiply CI cost). GitHub’s merge API still enforces **all** required checks on each attempt. Privileged steps never check out the fork head; policy comes from the PR **base** SHA only.

## Prerequisites

- Client `trigger-obs-aw-schedule-frequent.yml` must be installed (distribution).
- Prelude allows registry id `obs:automerge` (same Control Plane dashboard gate as the PR automerge path).
- For armed same-repo merges: the PR was previously armed by `obs-aw-automerge.yml` after approve.
- For fork completion: consumer `forks.mode: author-association`, TokenPolicy with `members: read` when proving private-org `MEMBER`, and an effective trigger label on the PR.

## Usage

Jobs:

- `discover`: paginate open PRs; keep armed same-repo candidates **or** eligible forks; apply base-SHA trigger-label and weekday filters (policy cached by SHA); take a rotating matrix batch (default 100). Each candidate includes `kind` (`armed` or `fork`). No-op when none match.
- `merge` (matrix per candidate): Vault mint when `shared-token-policy` is set; `validateAutomergePr.ts` + collection gate bound to the matrix/base SHAs (Vault token preferred for MEMBER proof); for `kind=fork`, fail closed when consumer `apm.yml` sets custom autoapprove instructions, then ensure non-author APPROVE + assert; then REST squash-merge via `automerge_squash_merge_at_sha` (reasserts approval for the validated head). Soft-succeed only for explicit pending-check, weekday deferral, label skip, or already-merged responses; other failures fail that matrix cell.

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
- [Non-dependency Automerge user journeys](../user-guide/automerge-user-journeys.md) (Journey 4)
