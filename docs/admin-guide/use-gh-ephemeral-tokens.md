# Use GitHub ephemeral tokens

## Overview

Many agentic workflows call [`elastic/oblt-actions/github/create-token@v1`](https://github.com/elastic/oblt-actions/tree/v1/github/create-token) to mint short-lived tokens instead of storing long-lived repository secrets. This guide summarizes when and how token policies apply in `oblt-aw`.

For Platform Engineering policy and catalog authoring rules, see [Ephemeral tokens / GitHub Actions](https://codex.elastic.dev/r/platform-engineering-productivity/tooling-services/services/ephemeral-github-tokens/github-actions).

## Prerequisites

- Consumer registration complete or in progress ([Registering resources](../onboarding/registering-a-repository.md)).
- Client templates grant `id-token: write` on the client entrypoint job (for example `run-obs-aw-pull-request`) when the call chain includes `create-token` ([Client template index](../workflows/obs-aw-client-template.md)).

## Two token-policy fields (consumer repos)

Per-repository entries in `config/<org-key>/active-repositories.json` include:

| Field | Purpose |
|-------|---------|
| `ai-assets-token-policy` | Separate per-repo Backstage policy for private APM package clones during [aw-resolve-agentic-assets](../workflows/aw-resolve-agentic-assets.md). Use `""` when the job `GITHUB_TOKEN` is sufficient. Never reuse a shared `job_workflow_ref` on the public resolve reusable; bind the caller with `workflow_ref` (see [AI-assets TokenPolicy](#ai-assets-tokenpolicy)). |
| `pin-class` | `development` installs pin client `uses:` at `@main`; `production` installs pin at `tags.current` after the first promote. `elastic/oblt-aw` must be `development`. |
| `workflow-token-policy` | Explicit Backstage policy name for agentic workflow `create-token` steps (exposed as `shared-token-policy` via [aw-prelude](../workflows/aw-prelude.md)). Use `""` only when callers should skip minting and use the job `GITHUB_TOKEN` (no re-trigger / no Vault app identity). New consumers need a non-empty value plus a catalog TokenPolicy whenever ephemeral tokens are required. |

Example registration object shape:

```json
{
  "repository": "elastic/<repo>",
  "pin-class": "production",
  "workflow-token-policy": "token-policy-<12-char sha256>",
  "ai-assets-token-policy": ""
}
```

Details: [distribute-client-workflow — distribution configuration contract](../operations/distribute-client-workflow.md).

## Catalog TokenPolicy (mandatory for new consumers)

Every newly registered consumer repository needs a Backstage **TokenPolicy** in `elastic/catalog-info` **before** merging the `oblt-aw` registration to `main`:

- `bound_claims.workflow_ref` must match the client trigger glob with a ref wildcard (for example `elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*`). Do not pin `@refs/heads/main` only: distribute may label install PRs with `backport-active-all`, and OIDC claims include the ref that ran.
- `additional_permissions` is the union of permissions required by workflows in the org registry.

```text
# Correct: ref wildcard
elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*

# Incorrect for distribute/backport refs
elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@refs/heads/main
```

Full procedure and YAML template: [Registering resources](../onboarding/registering-a-repository.md).

## AI-assets TokenPolicy

When `apm install` must clone private packages (for example from `elastic/observability-robots`), set a **dedicated** `ai-assets-token-policy` per consumer repository. Do **not** share one Vault role across repos and do **not** bind `job_workflow_ref` to `elastic/oblt-aw/.github/workflows/aw-resolve-agentic-assets.yml` — that public reusable is callable from any GitHub repository, and `job_workflow_ref` is identical for every caller.

Rules:

1. Create a separate catalog TokenPolicy (least privilege: usually `contents: read` on the private package repo only).
2. Set `bound_claims.workflow_ref` to a **caller** pattern for that consumer (never `job_workflow_ref` on the resolve reusable).
3. Prefer `elastic/<repo>/.github/workflows/trigger-<org>-aw-*.yml@*` when that path is free. Vault role names are `token-policy-` plus the first 12 hex chars of SHA-256 of the claim path **without** `@ref`. That path is often already used by `workflow-token-policy`; if so, use `elastic/<repo>/.github/workflows/*.yml@*` instead so the AI-assets role name stays unique while remaining scoped to that repository’s workflows.
4. Pass the new role name in `config/<org-key>/active-repositories.json` as `ai-assets-token-policy` (create-token always passes `token-policy` explicitly for these wildcards).

Current obs examples: `elastic/oblt-cli` → `token-policy-e8b7f519a7b1`, `elastic/oblt-framework` → `token-policy-ea3856b86b85`, `elastic/oblt-robot` → `token-policy-7a3d90ced090`.

## Framework fixed policies

Some framework workflows use explicit policy ids in YAML (not copied into consumer repos). Role names are `token-policy-` plus the first 12 hex chars of SHA-256 over the **workflow path only** (no `@ref`).

**Per-org entrypoints** (required so catalog-info selectors and pr-approval stay within one Backstage org). Unsuffixed `distribute-client-workflow.yml` / `sync-control-plane-dashboard.yml` are legacy fan-out stubs and do not mint:

| Workflow | Policy id (in this repo) |
|----------|--------------------------|
| [distribute-client-workflow-obs](../workflows/distribute-client-workflow.md) | `token-policy-b30d4481761c` |
| [distribute-client-workflow-security](../workflows/distribute-client-workflow.md) | `token-policy-63c1b5b6691c` |
| [gh-aw-onboard-repository-docs](../workflows/gh-aw-onboard-repository.md) | `token-policy-1419ecc5976b` |
| [gh-aw-onboard-repository-obs](../workflows/gh-aw-onboard-repository.md) | `token-policy-57e2e7e12229` |
| [gh-aw-onboard-repository-security](../workflows/gh-aw-onboard-repository.md) | `token-policy-6694f8b00a76` |
| [sync-control-plane-dashboard-obs](../workflows/sync-control-plane-dashboard.md) | `token-policy-a95a5021fec0` |
| [sync-control-plane-dashboard-security](../workflows/sync-control-plane-dashboard.md) | `token-policy-16edac196fcc` |

When adding another org, create matching entrypoints and catalog TokenPolicies — see [Add a new org key](add-a-new-org.md).

Their `permissionset.selector` lists in `elastic/catalog-info` must cover the repositories that org’s sync/distribute jobs touch. Control-plane key `docs` has its own **onboard** lock/role; sync/distribute/settings still use the **`obs`** policies and engineering tree until Backstage labels and `-docs` entrypoints match. Weekly `update-token-policy-obs-repositories` rebuilds selectors from `resources/github/engineering/<org>/` (one PR per org via `--org`) and does not read `active-repositories.json`. See [Registering resources](../onboarding/registering-a-repository.md) and [Add a new org key](add-a-new-org.md).

## Example: workflow without repository secrets

[obs-aw-security-detector](../workflows/obs-aw-security-detector.md) declares no `secrets` on `workflow_call`. When `shared-token-policy` is set, issue creation mints an ephemeral token so downstream issue-triggered workflows can run; when empty, it uses `GITHUB_TOKEN` (no re-trigger). The client template must include `id-token: write` on the client entrypoint job (for example `run-obs-aw-pull-request`) whenever minting is used.

## Nested GH-AW lock workflows

Issue-fixer wrappers call locked workflows in [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) with `github-token-policy: ${{ inputs.shared-token-policy }}`. Issue-triage and dependency-review call the in-repo locks [`gh-aw-issue-triage.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml) and [`gh-aw-dependency-review.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-dependency-review.lock.yml) the same way; each lock maps that input to `WORKFLOW_TOKEN_POLICY` for the shared [`ephemeral-github-token`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/ephemeral-github-token.md) fragment (env resolve, same pattern as onboard-repository). When that value is non-empty, lock jobs mint via `create-token` in the same job that writes labels, comments, pull requests, or reviews, so those writes re-trigger other workflows (`GITHUB_TOKEN` writes do not). The caller job must grant `id-token: write`. Leave `github-token-policy` empty to keep `GITHUB_TOKEN` / `GH_AW_GITHUB_TOKEN` for nested lock writes (no mint in the lock; label writes will not re-trigger downstream workflows).

Automerge splits identities by PR author so approve never self-APPROVEs: `approve` / in-repo [`gh-aw-autoapprove`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-autoapprove.lock.yml) passes empty `github-token-policy` (`GITHUB_TOKEN` / `github-actions[bot]`) for Vault, Dependabot, Renovate, and other same-repo authors; when the author is `github-actions[bot]` or the PR is from a fork, it passes `shared-token-policy` so Vault submits the review (`verify` requires a non-empty policy when the author is `github-actions[bot]`). Automerge continues via job `needs` and does not need review writes to re-trigger workflows. The `verify` job mints a Vault token only when `shared-token-policy` is non-empty **and** the PR head is same-repo, so author-association `MEMBER` can resolve private org membership (`members: read` on the TokenPolicy — see [Automerge rejects MEMBER as CONTRIBUTOR](../troubleshooting/common-problems/automerge-author-association-contributor.md)). Fork `pull_request` runs do not expose OIDC `id-token`, so verify skips Vault mint there, uses `GITHUB_TOKEN`, and fails closed for MEMBER evidence. Merge jobs (`automerge` / `rest-merge`) mint a Vault-app token when `shared-token-policy` is non-empty so REST merges run as that app (needed with `pull_request_bypassers` for CODEOWNERS-protected repos; Apps cannot be listed in `CODEOWNERS`); when empty they use `GITHUB_TOKEN`.

## Troubleshooting OIDC / create-token failures

See [create-token or OIDC failures](../troubleshooting/common-problems/create-token-or-oidc-failures.md). Maintainer checklist: [Troubleshoot an error](../troubleshooting/troubleshoot-an-error.md). Registration detail: [Registering resources — troubleshooting](../onboarding/registering-a-repository.md#troubleshooting).

## See also

- [Add a new org key](add-a-new-org.md) — org-scoped sync/distribute TokenPolicies
- [aw-prelude](../workflows/aw-prelude.md) — `token-policy` output
- [aw-resolve-agentic-assets](../workflows/aw-resolve-agentic-assets.md) — `ai-assets-token-policy` and APM installs
- [Configure a GitHub secret](configure-a-github-secret.md) — when long-lived secrets are still required
- [Registering resources](../onboarding/registering-a-repository.md)
