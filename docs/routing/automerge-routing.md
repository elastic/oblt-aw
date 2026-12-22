# Automerge Routing

## Overview

Client template chains:

- `trigger-obs-aw-pull-request.yml` → `obs-aw-event-pull-request.yml` → `obs-aw-automerge.yml` (validate, approve, try merge, REST retry, **arm** if checks pending)
- `trigger-obs-aw-schedule-frequent.yml` → `obs-aw-event-schedule.yml` (`schedule-profile: frequent`) → `obs-aw-automerge-deferred.yml` (Vault REST merge for armed same-repo PRs; Vault validate/approve/merge for policy-eligible forks)

How-tos: [Automerge dependency PRs](../user-guide/automerge-dependency-prs.md), [Automerge any PR based on conditions](../user-guide/automerge-any-pr.md). Journeys: [Automerge user journeys](../user-guide/automerge-user-journeys.md). Collection catalogue: [Automerge dependency collections](../user-guide/automerge-services.md). Dashboard and `apm.yml` policy: [Configure Automerge](../user-guide/configure-automerge.md).

Routed workflow sources:

- `.github/workflows/obs-aw-automerge.yml` — PR path (`verify`, `check-dependency-collection`, `approve`, `assert-approved-review`, `automerge`, `rest-merge`, `arm-for-deferred-merge`, `report-automerge-outcome`)
- `.github/workflows/obs-aw-automerge-deferred.yml` — frequent schedule profile (`discover`, matrix `merge`)

**Approve (PR path):** Nested in-repo `gh-aw-autoapprove` picks a token so the approver is never the PR author (GitHub rejects self-APPROVE). Default is empty `github-token-policy` → `GITHUB_TOKEN` / `github-actions[bot]`. Pass `shared-token-policy` (Vault) when the author is `github-actions[bot]` or the PR is from a fork (`pull_request` `GITHUB_TOKEN` is read-only for forks). Control-plane bot logins come from [allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) and are synced onto the autoapprove source with `make sync-allowed-pr-authors`; consumer `apm.yml` policy may extend authors, forks, trigger labels, allowed UTC weekdays, and merge method, but not through `shared-allowed-pr-authors-*` inputs.

**Merge strategy (CI-duration independent):**

1. **PR path** tries a SHA-bound REST merge (`automerge`; default squash, or consumer `merge-method` rules), then one more Vault REST attempt (`rest-merge`).
2. If checks are still pending → `arm-for-deferred-merge` upserts the bot-authored armed comment (`<!-- obs-aw-automerge:armed sha=<head> -->`). Outcome success = merged, armed, or soft-succeed on `not_ready`.
3. **Frequent schedule profile** (client cron every 15 minutes) lists open **armed** same-repo PRs and **policy-eligible fork** PRs (effective trigger label + `forks.mode: author-association` on the base-SHA policy). Armed PRs retry REST merge as the Vault app. Fork candidates mint Vault (OIDC is available on schedule), re-run validate/collection (including private-org `MEMBER`), submit APPROVE as Vault, then REST merge. Classic `pull_request_bypassers` / ruleset Integration `bypass_actors` apply on direct REST merge as that app only.

Required checks are enforced by GitHub’s merge API on every attempt — this automation only chooses **when** to wake up. There is **no** Buildkite status-success route for automerge (status stays ESTC-failure only).

## Usage

Both workflows require prelude to allow registry id `obs:automerge` (see `docs/workflows/aw-prelude.md`).

### `pull_request` events

- `github.event.action` is one of `opened`, `synchronize`, `reopened`, `labeled`
- Ingress stays wide (prelude + action + E2E skips only). Author, fork, and trigger-label gates run in verify against consumer `apm.yml` policy
- Verify fail-closes on that policy (defaults = bot allow-list + merge-ready + same-repo) and reads `apm.yml` from the PR base SHA. Without an effective trigger label, verify soft-skips quietly (no verify-gate PR comment, including author/fork/draft). Other skip reasons post a comment only after a trigger label is present

### `schedule` / `workflow_dispatch` (deferred / trusted completion)

- Client cron or manual dispatch of `trigger-obs-aw-schedule-frequent.yml` (`schedule-profile: frequent`)
- **Armed same-repo:** open PRs with a `github-actions[bot]` armed marker for the current head (approve already ran on `pull_request`)
- **Forks:** open non-draft fork PRs when base-SHA policy has `forks.mode: author-association`, an effective trigger label, and an allowed UTC weekday — schedule validates, approves, and merges (PR path cannot)
- No-op when discover finds no candidates

## Mandatory requirements evaluated at runtime

**`obs-aw-automerge.yml` / `obs-aw-automerge-deferred.yml` — verify** (`scripts/obs/validateAutomergePr.ts`):

| Requirement | Details |
|---------------|---------|
| Author | Control-plane bots ([allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json)) always allowed; consumer `workflows.automerge.policy.authors` may use `allow-list` extras or `author-association`. GraphQL `app/<slug>` is normalized to `<slug>[bot]` before matching |
| Token policy | Non-empty `shared-token-policy` required when author is `github-actions[bot]` |
| Label | At least one effective trigger label (`oblt-aw/ai/merge-ready` always; plus optional `policy.trigger-labels`). The latest timeline `labeled` event for that label must be from an allowed actor (default: `elastic-vault-github-plugin-prod[bot]` only; consumer `label-actors.allow` adds extras); timeline read failures fail closed |
| PR state | Not a draft |
| Branch origin | Default same-repo only; `policy.forks.mode: author-association` allows forks when association/membership matches. On `pull_request`, forks soft-skip Vault mint and do not approve/merge; schedule completes eligible forks |
| Refs | Head ref ≠ base ref |
| Weekday | Optional `policy.allowed-days-of-week` (UTC). Omitted or empty means all days. Malformed values fail closed. Verify may proceed on a blocked day so approve/arm can run; merge rechecks immediately before the REST call |
| Required approvals | Optional `policy.required-approvals.logins` must be `APPROVED` on the live head at merge time (soft-defer when missing; rejected reviews fail closed). Optional `policy.required-approvals.codeowners.require` disables Vault merge bypass (optionally limited by `codeowners.paths`) so classic CODEOWNERS applies |

**Collection gate** (`scripts/obs/checkAutomergeDependencyCollection.ts`):

| Requirement | Details |
|---------------|---------|
| Classification | Changed file paths on the PR are matched against [config/obs/automerge-dependency-collections.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/automerge-dependency-collections.json) (`file-glob` per collection). When both a specific collection and `all-files` match, the specific collection wins. |
| Enabled collections | Only collections enabled on the Control Plane dashboard (`obs:automerge:<collection-id>` sub-feature checkboxes under Automerge) proceed to `approve` and `automerge`. The parent `obs:automerge` checkbox must also be enabled. `all-files` defaults to off. |
| Fleet suspend | Optional per-collection `suspended` / `suspend-reason` in the same catalogue blocks that collection for every consumer. Dashboard enablement does not override it. |
| Content deny | Optional per-collection `content-deny-rules` can block PRs when PR diffs match `match.action-ref` globs (for example HashiCorp Actions on `github-actions`). Missing patches fail closed while a rule applies. |
| All-files path policy | When the matched collection is `all-files`, consumer `workflows.automerge.policy.paths` allow/deny globs further restrict eligibility (deny wins; omitted paths leave scope unrestricted). |
| CODEOWNERS enforcement | When `required-approvals.codeowners.require` applies (all files, or paths match), the collection gate sets `codeowners-enforcement` so merge jobs skip Vault minting. |
| Skipped PRs | When classification fails, the collection is not enabled, fleet suspend or content deny blocks the PR, or `all-files` path policy rejects the change, the job posts or updates a single PR comment (marker `obs-aw-automerge:dependency-collection-gate`) and downstream jobs do not run. |

**`approve` job:** Nested `gh-aw-autoapprove` uses author-aware `github-token-policy` (Vault for `github-actions[bot]` authors and fork PRs; otherwise `GITHUB_TOKEN`). Eligible success must submit a review with `event=APPROVE` (not COMMENT). **`assert-approved-review`** then checks the live head (rejects stale event SHAs), requires a non-author whose latest decisive review is `APPROVED`, and exposes `reason` so outcome comments do not mislabel API failures as missing approval. For repos with “Require review from Code Owners”, either add the Vault app to classic branch-protection `pull_request_bypassers` and merge as that app, or set `required-approvals.codeowners.require: true` (with optional `paths`) so Automerge skips Vault bypass (see [obs-aw-automerge.md](../workflows/obs-aw-automerge.md#codeowners-and-ephemeral-tokens)).

**`assert-approved-review` job:** Fail-closed check that a non-author `APPROVED` review exists for the current head before `automerge` runs. COMMENT-only eligibility fails here with an explicit missing-APPROVE outcome comment.

**Deferred discover** (`scripts/obs/discover_armed_automerge_prs.sh`): emits `kind=armed` (same-repo + armed marker) or `kind=fork` (policy-eligible labeled fork). Forks never use armed markers as authorization. Skips candidates whose base-SHA policy `allowed-days-of-week` excludes today’s UTC weekday.

**Required checks:** Validated by GitHub’s merge API on every PR-path and deferred-merge attempt, not by `validateAutomergePr.ts`.

## Configuration

The routed workflows use `GITHUB_TOKEN` with the permissions listed in `obs-aw-automerge.md` and `obs-aw-automerge-deferred.md`.

Client `trigger-obs-aw-schedule-frequent.yml` needs `contents: write` on the entrypoint job (union includes automerge-deferred merge).

## References

- [Configure Automerge](../user-guide/configure-automerge.md)
- `docs/workflows/obs-aw-automerge.md`
- `docs/workflows/obs-aw-automerge-deferred.md`
- `docs/workflows/obs-aw-client-template.md`
