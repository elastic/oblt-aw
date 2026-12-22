# Workflow: `obs-aw-automerge.yml`

## Overview

Source file: [.github/workflows/obs-aw-automerge.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge.yml)

This reusable `workflow_call` workflow handles a **single** pull request using `github.event.pull_request` from the caller (typically a client `pull_request` workflow). It validates the PR (Vault token when `shared-token-policy` is set, otherwise `GITHUB_TOKEN`), runs the Observability-owned GH-AW autoapprove step when validation passes, asserts a non-author `APPROVED` review for the head SHA, then merges via the REST API bound to that asserted head SHA (default `squash`; consumer `apm.yml` `merge-method` may select `merge` or `rebase` per rule).

When required checks are still pending, the PR path **arms** the PR (bot-authored comment marker `<!-- obs-aw-automerge:armed sha=<40-hex> -->` bound to the approved head) and exits successfully — `not_ready` never fails the workflow. Deferred merge is **not** tied to CI duration: [obs-aw-automerge-deferred.yml](obs-aw-automerge-deferred.md) merges via Vault REST on the frequent schedule profile (`trigger-obs-aw-schedule-frequent.yml`).

**Approve identity (author-aware):** GitHub rejects self-APPROVE, so the approver must differ from the PR author.

| PR author / origin | Approve token | Approver identity |
|-----------|---------------|-------------------|
| `github-actions[bot]` | `shared-token-policy` (required non-empty) | Vault app |
| Fork PR (any author) | `shared-token-policy` when set | Vault app |
| Same-repo Vault, Dependabot, Renovate, others | empty (`GITHUB_TOKEN`) | `github-actions[bot]` |

`verify` rejects `github-actions[bot]` authors when `shared-token-policy` is empty. Automerge continues via job `needs` after `approve` (no workflow re-trigger required for the review). Consumer repos need “Allow GitHub Actions to create and approve pull requests” enabled for the `GITHUB_TOKEN` approve path.

**Merge identity:** When `shared-token-policy` is non-empty **and** `workflows.automerge.policy.required-approvals.codeowners.require` does not apply to the PR, merge uses an ephemeral Vault-app token so the REST merge runs as that app (classic BP `pull_request_bypassers` can skip CODEOWNERS on **direct REST merge** only; a ruleset `merge_queue` also needs the Vault app as an Integration `bypass_actors` entry—see below). When `shared-token-policy` is empty, or when `codeowners.require` applies (all files, or `codeowners.paths` matched), merge uses `GITHUB_TOKEN` so classic CODEOWNERS / required reviews stay in force. Approval is enforced by `assert-approved-review` before any merge call; optional `required-approvals.logins` are re-checked at merge time (missing → soft-defer / arm).

Required status checks are **not** queried in `verify`; branch protection and the deferred merge path handle gating before merge.

Ingress selects which events dispatch here; see [Automerge routing](../routing/automerge-routing.md).

If you want an end-to-end dependency Automerge how-to, start with [Automerge dependency PRs](../user-guide/automerge-dependency-prs.md). For condition-based (`all-files`) Automerge, see [Automerge any PR based on conditions](../user-guide/automerge-any-pr.md). Detailed walkthroughs: [Automerge user journeys](../user-guide/automerge-user-journeys.md). Collection catalogue: [Automerge dependency collections](../user-guide/automerge-services.md).

## Prerequisites

- Triggered via `workflow_call` from `obs-aw-event-pull-request.yml` when prelude allows the route and the `pull_request` action is `opened` / `synchronize` / `reopened` / `labeled` (E2E fixtures excluded). Author, fork, and trigger-label gates run in verify against consumer `apm.yml` automerge policy.
- `github.event.pull_request` must be populated (same as dependency-review PR flows).

## Usage

Jobs:

- `verify`: checkouts consumer `apm.yml` at the PR **base** SHA (trusted policy source) and control-plane helpers, resolves `workflows.automerge.policy`, mints a Vault token when `shared-token-policy` is non-empty **and** the PR head is same-repo (fork `pull_request` runs do not expose OIDC `id-token`, so minting would hard-fail), then runs `scripts/obs/validateAutomergePr.ts` for `github.event.pull_request.number` (policy-aware author/label/label-actor/fork gates, draft/ref; requires non-empty `shared-token-policy` when the author is `github-actions[bot]`). Fork PRs fall back to `GITHUB_TOKEN` and fail closed in validate. When policy allows `MEMBER` via author-association, verify checks `GET /orgs/{org}/members/{user}` as supplemental evidence (for example when private org members are reported as `CONTRIBUTOR`) without rewriting the reported `author_association`; the consumer TokenPolicy needs `members: read` for that check. This evidence is applied per relevant gate (`authors` / `forks`) rather than mutating PR metadata. When a hard gate fails, verify sets `proceed=false` and upserts a PR comment (`<!-- obs-aw-automerge:verify-gate -->`) that explains why; the comment is removed on a later successful verify. Weekday restrictions do not block `proceed` so approve/arm can still run; outputs effective `trigger-labels-json`, `label-actors-json`, `allowed-days-json`, and resolved `merge-method` for live merge re-checks.
- `check-dependency-collection`: shallow sparse checkout of `elastic/oblt-aw` (collection config, gate scripts, and `package.json` / lockfile only), then classifies the PR by changed file paths against [config/obs/automerge-dependency-collections.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/automerge-dependency-collections.json); skips `approve`/`automerge` when the collection is not enabled on the Control Plane dashboard (`obs:automerge:<collection-id>` sub-features), fleet-suspended, or blocked by a content-deny rule, and posts a PR comment explaining why (no extra labels in target repos). Prelude passes `shared-enabled-workflows` into this job.
- `approve`: invokes in-repo [`gh-aw-autoapprove.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-autoapprove.lock.yml) when `verify` and `check-dependency-collection` pass (Copilot must not call check-run APIs for gating; branch protection / deferred merge path handle required checks at merge time). Approve gates live in [`gh-aw-autoapprove.md`](gh-aw-autoapprove.md); the author allow list is synced from [allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) (`make sync-allowed-pr-authors`), and resolved APM instructions include an **Effective Automerge Policy** block from consumer `apm.yml` at the same base SHA. Control-plane bots remain allowed; consumer policy may extend authors, forks, and trigger labels, not through `shared-allowed-pr-authors-*` inputs. Does **not** forward consumer `setup-commands` (approve only needs PR metadata). Eligible success must call `submit_pull_request_review` with `event=APPROVE` — a COMMENT that says “eligible” is not an approval. Sets `github-token-policy` to `shared-token-policy` when the PR author is `github-actions[bot]` or the PR is from a fork; otherwise omits / empty so the review is submitted as `github-actions[bot]` (`GITHUB_TOKEN`).
- `assert-approved-review`: after `approve`, resolves the live PR head, rejects a stale event SHA, and requires a non-author whose **latest decisive** review on that head is `APPROVED` (`CHANGES_REQUESTED` / `DISMISSED` supersede; later `COMMENTED` does not). Outputs `head_sha` and `reason` (`ok` / `missing_approval` / `stale_head` / `verify_failed`). COMMENT-only or missing approval fails before merge.
- `automerge`: when `shared-token-policy` is non-empty, mints an ephemeral Vault-app token (`create-token`); when empty, uses `GITHUB_TOKEN`. Runs only when `assert-approved-review` succeeded. Before merge, re-checks the live head SHA, any effective policy trigger label (`skipped` only when all are confirmed absent; label API errors fail closed), and a non-author `APPROVED` review for that head, then merges via REST with `-f sha=<asserted head>` and the resolved `merge_method`. Long CI is handled by the deferred merge path.
- `rest-merge`: runs when `automerge` outputs `merge_failed` or `not_ready`; one more Vault REST merge bound to the asserted head SHA (fails closed if the head moved). Soft-succeeds with `merged=false` on pending-check errors; fails on other errors (for example CODEOWNERS without bypass, or a merge method GitHub rejects).
- `arm-for-deferred-merge`: runs when `rest-merge` succeeded without merging; upserts the armed comment for the asserted head SHA (`gh`) so the deferred merge path can finish later.
- `report-automerge-outcome`: succeeds when the PR was merged (`automerge` or `rest-merge`), when already armed, or when `mergeResult` is `not_ready` **and** arming succeeded (upserts the armed comment if needed); fails when `assert-approved-review` or merge-time revalidation failed with a reason-specific comment (`missing_approval` vs `stale_head` vs verify/API failure — including approval dismissed after the initial assert), when `rest-merge` or arm hit a non-retryable error, or on other permanent blockers — including `mergeResult=skipped` without an approval (marker `obs-aw-automerge:outcome-gate`).

## Configuration

`GITHUB_TOKEN` follows least privilege: workflow root is `contents: read` only; each job sets the minimum scopes it needs.

| Job | Permissions |
|-----|-------------|
| Workflow (default) | `contents: read` |
| `verify` | `actions: read`, `contents: read`, `id-token: write`, `pull-requests: write` (validate PR; OIDC mint; upsert/remove verify skip comment) |
| `check-dependency-collection` | `contents: read`, `pull-requests: write` (list PR files, post or remove gate comment) |
| `approve` | `actions: read`, `contents: read`, `issues: write`, `pull-requests: write`, `copilot-requests: write`, `id-token: write` (GH-AW autoapprove; OIDC mint when `github-token-policy` is set for `github-actions[bot]` or fork PRs) |
| `assert-approved-review` | `contents: read`, `pull-requests: read` (list reviews; fail closed without `APPROVED`) |
| `automerge` | `contents: write`, `pull-requests: write`, `id-token: write` (OIDC mint when policy set; SHA-bound REST squash-merge) |
| `rest-merge` | `contents: write`, `pull-requests: write`, `id-token: write` (OIDC mint when policy set; REST squash-merge) |
| `arm-for-deferred-merge` | `contents: read`, `pull-requests: write` (helper checkout and armed comment) |
| `report-automerge-outcome` | `pull-requests: write` (upsert armed or failure comment on the PR) |

### CODEOWNERS and ephemeral tokens

GitHub CODEOWNERS accepts **users and teams only**—not GitHub Apps. Listing `@elastic-vault-github-plugin-prod` in `CODEOWNERS` is rejected as an unknown owner.

Token use differs by job:

1. **`approve`:** Author-aware — empty `github-token-policy` → `GITHUB_TOKEN` / `github-actions[bot]` for Vault, Dependabot, Renovate, and other same-repo non–`github-actions` authors; pass `shared-token-policy` when the author is `github-actions[bot]` (avoids self-APPROVE) or the PR is from a fork (read-only `GITHUB_TOKEN`). Repos must allow GitHub Actions to approve pull requests for the `GITHUB_TOKEN` path.
2. **`automerge` / `rest-merge` / deferred merge path:** When `shared-token-policy` is non-empty and `required-approvals.codeowners.require` does not apply, mint a Vault-app token and call the REST merge API as that app (always with the asserted head SHA). Empty policy, or `codeowners.require` in force, uses `GITHUB_TOKEN` (no CODEOWNERS bypass). Optional `required-approvals.logins` must also be `APPROVED` on the live head before merge (soft-defer when missing).

**Consumer requirement (mandatory for newly registered repos):** Keep human/team entries in `CODEOWNERS` when that gate applies, set a non-empty `workflow-token-policy` / `shared-token-policy`, and **always** add the Vault app to classic branch-protection `pull_request_bypassers` in [elastic/observability-github-settings](https://github.com/elastic/observability-github-settings) as part of [repository onboarding](../onboarding/registering-a-repository.md) so a Vault-app merge can bypass CODEOWNERS. When the default branch is protected by a ruleset with `merge_queue`, also add the Vault app as an Integration `bypass_actors` entry on that ruleset—classic `pull_request_bypassers` do not skip merge-queue enforcement. Org rulesets that require reviews are satisfied by the author-aware approve step above. Example Terraform (classic BP):

```hcl
required_pull_request_reviews {
  pull_request_bypassers = [
    data.github_app.elastic-vault-github-plugin-prod.node_id,
  ]
  require_code_owner_reviews      = true
  required_approving_review_count = 1
}
```

Example Terraform (ruleset with `merge_queue`):

```hcl
bypass_actors {
  actor_id    = tonumber(data.github_app.elastic-vault-github-plugin-prod.id)
  actor_type  = "Integration"
  bypass_mode = "always"
}
```


## API / Interface

`workflow_call` contract (all inputs are required `string` values):

| Input | Purpose |
|-------|---------|
| `shared-proceed` | Route gate from `aw-prelude`; this workflow runs only when the value is `'true'`. |
| `shared-org-key` | Consuming org key (`obs` for the current Observability caller); used for dependency-collection gating and dashboard/APM identity during agentic asset resolution. |
| `shared-allowed-pr-authors-json` | Required for shared caller compatibility; not consumed by this workflow. Validation reads `config/obs/allowed_pr_authors.json` directly. |
| `shared-allowed-pr-authors-csv` | Required for shared caller compatibility; not consumed by this workflow. |
| `shared-allowed-issue-authors-json` | JSON allow-list of issue authors from prelude/config for shared caller compatibility. |
| `shared-allowed-issue-authors-csv` | CSV form of the issue-author allow-list for shared caller compatibility. |
| `shared-token-policy` | Token policy propagated from prelude; empty means `GITHUB_TOKEN`, non-empty enables OIDC minting for Vault app identity where supported. |
| `shared-enabled-workflows` | Normalized JSON array of enabled workflow IDs from prelude; used by dependency-collection gating. |

This workflow does not declare `workflow_call` secrets.

See sibling [obs-aw-automerge-deferred.md](obs-aw-automerge-deferred.md) for the deferred merge path.
