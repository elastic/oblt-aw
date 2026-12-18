# Registering resources for OBLT agentic workflows

## Overview

```mermaid
flowchart TD
  A[catalog-info TokenPolicy] --> B[oblt-aw active-repositories.json]
  B --> C[observability-github-settings bypassers]
  C --> D[observability-github-secrets when required]
  B --> E[distribute client triggers]
  B --> F[sync Control Plane dashboard]
  E --> G[Humans enable checkboxes]
  F --> G
```

Developer UX for the issue form: [Onboard a repository](../user-guide/onboard-a-repository.md).

:::{image} ../images/onboard-repository-issue-form.png
:alt: Onboard a repository issue form with Repository and Organization key fields
:screenshot:
:::

This guide onboards:

1. **GitHub repository** — Listed in `elastic/oblt-aw` under `config/<org-key>/active-repositories.json` so [distribute-client-workflow](../operations/distribute-client-workflow.md) can install the client template and [sync-control-plane-dashboard](../workflows/sync-control-plane-dashboard.md) can maintain the Control Plane dashboard issue.
2. **GitHub token policy (Backstage Resource) in `elastic/catalog-info`** — **Always** created for each newly registered consumer repository. It backs [elastic/oblt-actions/github/create-token@v1](https://github.com/elastic/oblt-actions/tree/v1/github/create-token) for installed `trigger-obs-aw-*.yml` client workflows where `GITHUB_TOKEN` is insufficient ([obs-aw-security-detector](../workflows/obs-aw-security-detector.md), automerge, nested GH-AW lock jobs such as issue-triage / dependency-review / issue-fixer, and others).
3. **Vault app bypassers in `elastic/observability-github-settings`** — **Always** add [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) for each newly registered consumer repository: classic BP `pull_request_bypassers` on the default branch for a new stack, or on every existing classic BP that already has `required_pull_request_reviews` when the stack already exists; and—when that stack already has a ruleset with `merge_queue`—a ruleset `bypass_actors` Integration entry so automerge’s direct REST merge is not blocked by “Changes must be made through the merge queue”. Automerge approves with an identity that is not the PR author (`GITHUB_TOKEN` / `github-actions[bot]` for Vault/Dependabot/Renovate; Vault for `github-actions[bot]`-authored PRs), then merges as Vault when `workflow-token-policy` is set. See [step 8](#steps).
4. **Consumer `CODEOWNERS` for distributed trigger clients** — **Always** assign the installed `trigger-<org>-aw-*` paths in the consumer repository’s `.github/CODEOWNERS` to the owning team (`@elastic/observablt-ci` for obs, `@elastic/obs-docs` for docs, `@elastic/elastic-endpoint` for security). Without that rule, distribute and other CI PRs that only change those files stall when branch protection requires a code-owner review. See [step 5a](#steps).
5. **Consumer Renovate ignore for distributed trigger clients** — **When Renovate is enabled** in the target repository (for example `renovate.json` / `renovate.json5` that extends Elastic’s shared preset), add a `packageRules` entry that disables updates for `.github/workflows/trigger-*-aw-*.yml`. Distribute owns those pins (`@main` / `@v0`); Renovate must not pin-digest or bump them. See [step 5b](#steps).

**Developer path:** prefer the issue form in [Onboard a repository](../user-guide/onboard-a-repository.md) (label `oblt-aw/onboard/repository`, agent [`gh-aw-onboard-repository`](../workflows/gh-aw-onboard-repository.md)). This page is the technical contract those automations must follow—including [Pull request inventory](#pull-request-inventory-separate-concerns) and [Automation contract](#automation-contract-gh-aw-onboard-repository).

The **catalog-info** token policy must be **merged and active** before you merge the **`elastic/oblt-aw`** change that adds the repository to `main`. Otherwise automation in the consumer repository can call `create-token` before the policy exists.

## Convention: Elastic organization and repository slug

Consumer repositories in this guide are always under the **`elastic`** GitHub organization. **`<repo>`** means the **repository slug only** (for example `oblt-cli`). Do not embed `elastic/` inside the placeholder—write the slug alone. Where GitHub or config requires **`owner/repo`**, use **`elastic/<repo>`** as the full name.

## Prerequisites

- Permission to open pull requests to **`elastic/oblt-aw`**, **`elastic/catalog-info`**, **`elastic/observability-github-settings`** (branch protection / `pull_request_bypassers` / merge-queue ruleset bypass), and (for secrets) **`elastic/observability-github-secrets`** as required by your team’s process.
- Settings layout in **`elastic/observability-github-settings`**: `resources/<settings-org>/<resource-type>/<repo>/` (for example `resources/obs/branch-protections/<repo>/`). Org keys, CODEOWNERS defaults, and settings TokenPolicy ids live in that repo’s [`orgs.json`](https://github.com/elastic/observability-github-settings/blob/main/orgs.json); see [CONTRIBUTING — Organization layout](https://github.com/elastic/observability-github-settings/blob/main/CONTRIBUTING.md#organization-layout). Map registration `config/<org-key>/` the same way as step **2e** (`docs` → `obs` until a `docs` entry exists). Catalog-info TokenPolicy layout: follow Platform Engineering / catalog maintainers.
- Target repository is **not** already listed in `config/<org-key>/active-repositories.json` for the chosen org key. If it is, stop (do not open duplicate registration PRs).

## Pull request inventory (separate concerns)

Open **one pull request per concern** (do not combine catalog, registration, settings, and secrets into a single PR). Preferred open order matches merge dependency:

```mermaid
flowchart LR
  P1[1 catalog-info] --> P2[2 oblt-aw]
  P2 --> P3[3 settings]
  P3 --> P4[4 secrets optional]
```

| Order | Repository | What changes | Required? | Agent phase |
|------:|------------|--------------|-----------|-------------|
| 1 | `elastic/catalog-info` | (a) Backstage TokenPolicy Resource for the consumer’s client `workflow_ref` (`trigger-*-aw-*.yml@*`). Derive `token-policy-<12-char sha256(workflow ref base)>` per step **2**. (b) Org-scoped allowlists per step **2e**: sync/distribute **and** `token-policy-observability-github-settings-<framework-suffix>.yaml` for the mapped control-plane / settings org (`obs` or `security`; `docs` still maps to `obs` until Backstage labels and `orgs.json` match). (c) Add `elastic/<repo>` to `token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml` (per-org onboard agent lock; `docs`/`obs`/`security` 1:1) so Phase 2 can open consumer CODEOWNERS / Renovate PRs. (d) Catalog PR body must include `Related issue: https://github.com/elastic/oblt-aw/issues/<N>`. Do **not** install the `onboard-phase2-ready` poller TokenPolicy in Phase 1 — that is separate platform infrastructure. | **Always** | **Phase 1** |
| 2 | `elastic/oblt-aw` | Add `{ "repository": "elastic/<repo>", "pin-class": "production", "workflow-token-policy": "token-policy-<12-char sha256(workflow ref base)>", "ai-assets-token-policy": "" }` to `config/<org-key>/active-repositories.json`. Copy **`spec.implementation.metadata.name`** from the merged catalog TokenPolicy (Vault role id). Do **not** use the Backstage Resource `metadata.name` (`token-policy-<repo>-oblt-aw`). `pin-class` is `development` only for guinea-pig repos; `elastic/oblt-aw` is always `development`. Keep JSON sorted and styled like neighboring entries. | **Always** | **Phase 2** |
| 3 | `elastic/observability-github-settings` | Add [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) to classic BP `pull_request_bypassers` under `resources/<settings-org>/branch-protections/<repo>/`. **Existing stack:** every classic `github_branch_protection` that already has `required_pull_request_reviews` (default branch and any other patterns already in the stack). **New stack:** default branch only (`pattern` + `repository_id` + `pull_request_bypassers`). When the stack already has a ruleset with `merge_queue`, add the same app as an Integration `bypass_actors` entry on that ruleset. **Add** to existing lists; do not remove other bypassers or change other BP/review attributes. **Do not** copy sibling stacks. | **Always** for classic BP; merge-queue ruleset bypass when `merge_queue` is present | **Phase 2** |
| 4 | `elastic/observability-github-secrets` | Provision consumer secrets discovered from org workflow docs (see [Consumer secrets discovery](#consumer-secrets-discovery)). | **When discovery returns a non-empty set**; otherwise skip and record “none” | **Phase 2** |
| 5 | `elastic/<repo>` (consumer) | Add or update `.github/CODEOWNERS` so installed client triggers are owned by the org team: `/.github/workflows/trigger-obs-aw-* @elastic/observablt-ci` (obs), `/.github/workflows/trigger-docs-aw-* @elastic/obs-docs` (docs), or `/.github/workflows/trigger-security-aw-* @elastic/elastic-endpoint` (security). Prefer these narrow globs; do not use a broad `trigger-*` pattern when the repo has unrelated `trigger-*` workflows. The owning team must have write access so GitHub treats the rule as valid. | **Always** | **Phase 2** |
| 6 | `elastic/<repo>` (consumer) | When Renovate is enabled: add a `packageRules` entry that sets `enabled: false` for `.github/workflows/trigger-*-aw-*.yml` (see [step 5b](#steps)). Skip when the repo has no Renovate config. | **When Renovate is enabled** | **Phase 2** |

**Agent phases:** Phase 1 opens inventory order **1** only. After that catalog PR is **merged** and vault-realizer has applied TokenPolicies, `onboard-phase2-ready` (or a human) checks **Phase 2** on the onboard issue; the agent then opens orders **2–6**. The host aborts (unchecks Phase 2 and comments) if Phase 1 selectors are missing in git or Vault cannot yet mint access to the consumer.

**Merge order (humans):** merge **catalog-info** before Phase 2 / before the **`elastic/oblt-aw`** registration PR. Merge settings (and secrets, if any) before relying on automerge or secret-backed workflows in production. Merge the consumer **CODEOWNERS** PR (and Renovate ignore PR when applicable) before or with the first distribute install PR so code-owner review can clear trigger-only changes and Renovate does not rewrite distributed pins. Auto-merge of these registration PRs is **out of scope**.

**Out of scope for registration PRs:** do not edit `config/<org-key>/workflow-registry.json`, client templates under `.github/remote-workflow-template/`, or Control Plane dashboard checkbox definitions. Those apply after registration via distribute / sync / human Control Plane dashboard opt-in.

## Consumer secrets discovery

Do **not** hardcode secret names in this onboarding guide. Required long-lived consumer secrets are declared on each workflow doc — primarily under **Prerequisites**, with **API / Interface** as the wrapper contract fallback.

Discovery procedure (agents and maintainers):

1. Read `config/<org-key>/workflow-registry.json`.
2. Build the **effective** workflow list for that org (same expansion sync uses):
   - For each id in top-level `include_common` (when present), look up that service in `config/common/services.json` and take its object (including `docs`).
   - Then append every local `workflows` entry.
   - Do **not** read only the local `workflows` array — shared services such as `estc-pr-buildkite-detective` live under `include_common` and would be skipped.
3. For every effective entry with a `docs:` path under this repository, **open that markdown file** and collect required consumer repository secret names:
   - Read **Prerequisites** first. When the doc says consumers provision or map a specific secret name (for example provision `BUILDKITE_LOGS_API_TOKEN`), use that consumer-facing name.
   - If Prerequisites only names the wrapper secret (or is silent) and **API / Interface** lists a required `Secret:`, use that name.
   - Union across **all** effective workflows for that org. Do **not** filter by `default_enabled`, “onboarding defaults”, maturity, or expected Control Plane dashboard opt-in. Skip missing docs paths or docs with no required secrets.
4. For each unique secret name, resolve the shared module in the checked-out `repos/observability-github-secrets` tree: search `conf/shared/**/*.tf` for that quoted name, or use the README Create Secret table (`secret=` query). The module path is relative to `conf/shared` (for example `buildkite/logs.tf` for `./cli secret -s`). Fail closed if a name cannot be resolved — do not invent modules.
5. If the union is empty **after** opening every effective docs path, skip the secrets PR and record “none”. Do not record “none” because only default-enabled workflows were inspected, `include_common` was ignored, or docs files were not opened.
6. If non-empty, open or update `conf/resources/<repo>/` (and `docs/<repo>.md`) so the project depends on each resolved shared module (scaffold with `./cli scaffold` / `./cli secret` when practical; otherwise mirror neighboring manifests). Never invent Vault paths or secret values.

Example: [obs-aw-estc-pr-buildkite-detective](../workflows/obs-aw-estc-pr-buildkite-detective.md) **Prerequisites** requires consumer secret `BUILDKITE_LOGS_API_TOKEN`.

## Automation contract (`gh-aw-onboard-repository`)

When the in-repo agent [`gh-aw-onboard-repository`](../workflows/gh-aw-onboard-repository.md) runs (route or Phase 2 poller `repository_dispatch` for the org lock), it must follow this page and:

1. **Inputs and phase** — Parse **repository** (`elastic/<repo>`), **organization key** (existing `config/<org-key>/` directory, today `docs`, `obs`, or `security`), and the **Phase 1 / Phase 2** checkboxes from the issue body. On missing/invalid inputs or an already-registered repository (when Phase 1 would register it), comment on the issue and stop.
2. **Phase gating** — **Phase 1** (checked on submit): open inventory order **1** only (catalog TokenPolicy + step **2e** allowlists + **onboard agent TokenPolicy selector** for `elastic/<repo>`). **Phase 2** (`onboard-phase2-ready` or human checks Phase 2 after the Phase 1 catalog PR is merged and those selectors are on main): open orders **2–6**. If Phase 2 is checked while required Phase 1 selectors are not on catalog-info default branch **or** Vault cannot mint onboard-agent access to the consumer, host **abort**: uncheck Phase 2, comment with the reason and the open catalog PR URL when present, and open no Phase 2 PRs. Readiness is about Phase 1 policies on `main` and realized for the onboard agent — not the poller schedule TokenPolicy.
3. **Retry safety** — Before opening PRs, search for **existing open** pull requests whose titles start with `[oblt-aw][onboard]` and that target the same `elastic/<repo>` (across allowlisted repos). Map matches to inventory concerns (catalog / registration / settings / secrets / codeowners / renovate). **Never duplicate** an open concern. **Gap-fill** missing concerns for the **active phase only**. Stop with **exact PR URLs** and next-step instructions when that phase’s inventory is complete. The `onboard-phase2-ready` poller (or checking Phase 2 / re-applying the onboard label) is the supported Phase 2 / retry path. Catalog-info PR bodies should include `Related issue: https://github.com/elastic/oblt-aw/issues/<N>` for humans and reviewers.
4. **Workspace trees** — Edit checked-out paths: `repos/catalog-info`, `repos/observability-github-settings`, `repos/observability-github-secrets`, the workflow repository root for `elastic/oblt-aw`, and `repos/consumer` for CODEOWNERS / Renovate in Phase 2. Match existing file layout and naming in those trees (settings stacks live under `resources/<settings-org>/…`). In the catalog-info tree (Phase 1), apply inventory order **1** fully: consumer TokenPolicy **and** step **2e** org-scoped sync/distribute **and** settings TokenPolicy allowlists **and** the onboard agent TokenPolicy selector.
5. **Discover `workflow_ref` values** — Derive the client trigger glob from `.github/remote-workflow-template/<org-key>/` (and the org’s matching client-template doc, such as [obs-aw-client-template](../workflows/obs-aw-client-template.md), [docs-aw-client-template](../workflows/docs-aw-client-template.md), or [security-aw-client-template](../workflows/security-aw-client-template.md)) so TokenPolicy `bound_claims.workflow_ref` is `elastic/<repo>/.github/workflows/trigger-<org>-aw-*.yml@*` (for example `trigger-obs-aw-*.yml@*`, `trigger-docs-aw-*.yml@*`, or `trigger-security-aw-*.yml@*`). The `@*` suffix is required so OIDC minting works on `main`, release/backport branches (distribute may label install PRs with `backport-active-all`), and PR merge refs.
6. **Consumer secrets** — In Phase 2, run [Consumer secrets discovery](#consumer-secrets-discovery) for the parsed org key. Open the secrets PR only when the resolved set is non-empty.
7. **PR policy** — Open **normal (non-draft)** PRs via safe-output `create-pull-request`, one concern each per the inventory above (phase-scoped). Assign a distinct `temporary_id` on each call (for example `aw_catalog`, `aw_catalog_settings`, `aw_obltaw`, `aw_settings`, `aw_secrets`, `aw_codeowners`, `aw_renovate`). Prefer folding step **2e** and the onboard selector into `aw_catalog`; use `aw_catalog_settings` only when gap-filling. **Do not merge** any PR. **Do not close** the onboard issue. Each PR `body` must be **valid Markdown with real newlines** (never escaped `\n`); keep it short and concern-specific.
8. **Issue comment** — Before finishing, call `add-comment` with: parsed repository and org-key; which phase ran; checklist of opened or skipped PRs for that phase; Phase 1 next step (merge catalog; Phase 2 normally auto-starts via `onboard-phase2-ready`) or Phase 2 merge order; that merges are **manual**; pointer to [Onboard a repository](../user-guide/onboard-a-repository.md) for post-merge Control Plane dashboard enablement. Use heading `## Onboarding update (Phase N)` and **update** that sticky comment on retries (do not stack another Phase N comment). The body must be **valid Markdown with real newlines** (never escaped `\n`). Prefer full `https://github.com/.../pull/<n>` URLs or `#aw_…` temporary IDs — not `owner/repo#n` or invented `pulls?q=` search links. For newly requested PRs, use matching `#aw_…` ids; on retry with already-open PRs, use real URLs from search / `gh pr list`.
9. **Failures** — On permission or token errors, comment what failed; never invent credentials or policies. Phase 2 abort uncheck is **host-owned** (not agent `update-issue`).

Manual maintainers may still use draft PRs for early review; the agent path does not.

## Steps

1. **Create the catalog token policy first, then add the repository to `elastic/oblt-aw`** — From an up-to-date `main`, prepare the consumer repository’s Backstage **`TokenPolicy`** change in **`elastic/catalog-info`** (open a **separate** PR once the manifest is authored—see [inventory](#pull-request-inventory-separate-concerns)). Then take the policy name from the TokenPolicy manifest’s **`spec.implementation.metadata.name`** (the value under the nested `metadata.name` inside the `TokenPolicy` resource; for example `token-policy-f36777a25870`) and use that exact string in the `elastic/oblt-aw` registration entry’s **`workflow-token-policy`** field. Only use **`""`** when you intentionally want callers to skip `create-token` and use the job `GITHUB_TOKEN` (no re-trigger / no Vault app identity). New consumers that need ephemeral tokens must set a non-empty catalog-backed policy. When `apm install` must clone private APM packages from other repositories, add a **second** catalog TokenPolicy for **`ai-assets-token-policy`**: bind caller `workflow_ref` for that repo only (never a shared `job_workflow_ref` on public `aw-resolve-agentic-assets.yml`). If `trigger-<org>-aw-*.yml` already names `workflow-token-policy`, use `elastic/<repo>/.github/workflows/*.yml@*` for the AI-assets role so the Vault role hash stays unique — see [AI-assets TokenPolicy](../admin-guide/use-gh-ephemeral-tokens.md#ai-assets-tokenpolicy). On the `elastic/oblt-aw` branch, identify the owning **`config/<org-key>/`** folder ([multi-org design](../architecture/multi-org-agentic-workflows.md)) and edit **`active-repositories.json`** to add an object with **`repository`** set to **`elastic/<repo>`**, **`pin-class`** (`production` for the shared train, `development` for guinea-pig repos that must stay on `@main`; **`elastic/oblt-aw` must be `development`**), **`workflow-token-policy`** set to that catalog policy name, and **`ai-assets-token-policy`** set to the AI-assets role name or `""` ([distribute-client-workflow](../operations/distribute-client-workflow.md), [aw-resolve-agentic-assets](../workflows/aw-resolve-agentic-assets.md)):

   ```json
   {
     "repositories": [
       {
         "repository": "elastic/<repo>",
         "pin-class": "production",
         "workflow-token-policy": "token-policy-<12-char sha256(workflow ref base)>",
         "ai-assets-token-policy": ""
       }
     ]
   }
   ```

   Commit on the `elastic/oblt-aw` branch and open a pull request to **`main`**, but **do not merge** that registration PR until **step 3** is complete.

   - **`id-token: write` on the client** — Confirm each [client template](../workflows/obs-aw-client-template.md) that needs OIDC grants **`id-token: write`** on the client entrypoint job (for example `run-obs-aw-pull-request`) so nested workflows can call `create-token`.

2. **Add the GitHub token policy in `elastic/catalog-info` (mandatory)** — In **[`elastic/catalog-info`](https://github.com/elastic/catalog-info)**, add or update the Backstage **`Resource`** / **`TokenPolicy`** for this consumer repository. Follow the [appendix template](#appendix-token-policy-yaml-template) and complete every subpoint below before opening the catalog PR (or fold them into one catalog PR as your process allows).

   - **a. `workflow_ref`** — Set `bound_claims.workflow_ref` to the installed client trigger glob with a ref wildcard (for example **`elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*`**, or **`…/trigger-docs-aw-*.yml@*`** for docs). Discover the trigger prefix from `.github/remote-workflow-template/<org-key>/` in **`elastic/oblt-aw`** (and the matching [client template](../workflows/obs-aw-client-template.md) / docs equivalents). Prefer one TokenPolicy per consumer repository using that glob. Do **not** pin `@refs/heads/main` only: distribute may apply `backport-active-all`, and client workflows then run from release branches; OIDC `workflow_ref` includes the ref that ran. Filename wildcards require an explicit `workflow-token-policy` / `token-policy` input on `create-token` (Vault cannot auto-derive the role from a single file path).

   - **b. `additional_permissions`** — Populate `permissionset.additional_permissions` with the **union** of GitHub permissions required to run the workflows you intend to enable for the selected org in `elastic/oblt-aw`’s `config/<org-key>/workflow-registry.json`. For each registry entry, use the matching **`docs/workflows/obs-aw-*.md`** (and routing docs where relevant) in `elastic/oblt-aw` to determine token, OIDC, and secret requirements. There is no single canonical YAML block maintained here (**Unknown**); Platform Engineering and **`elastic/catalog-info`** reviewers approve the final mapping ([Ephemeral tokens / GitHub Actions](https://codex.elastic.dev/r/platform-engineering-productivity/tooling-services/services/ephemeral-github-tokens/github-actions)). The shape is a mapping of permission names to access levels; for example (illustrative only—not the full union for any org):

     ```yaml
     additional_permissions:
       contents: write
       issues: write
       # Automerge verify: private-org MEMBER via GET /orgs/{org}/members/{user}
       members: read
       pull_requests: write
     ```

     When Automerge is in the enabled set (or you expect `authors.mode: author-association` with `MEMBER`), **always** include **`members: read`** and the Backstage tag `permission-members-read` on this consumer `workflow-token-policy`. Without it, private Elastic members often stay `CONTRIBUTOR` under `GITHUB_TOKEN` and verify skips approve/merge — see [Automerge rejects MEMBER as CONTRIBUTOR](../troubleshooting/common-problems/automerge-author-association-contributor.md). Do **not** add `members: read` only on control-plane policies (distribute, sync, onboard, release); those never mint the verify membership check.

   - **c. `TokenPolicy.metadata.name` (`token-policy-<12-char sha256(workflow ref base)>`)** — Derive the suffix from the **workflow ref base** (the `workflow_ref` value without the `@…` suffix), for example **`elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml`**. Set the nested name to **`token-policy-<12-char sha256(workflow ref base)>`**. Use that exact **`metadata.name`** value in the `elastic/oblt-aw` registration entry’s **`workflow-token-policy`** field once the catalog PR exists.

   - **d. Author the manifest** — Write the YAML file(s) under paths required by **`elastic/catalog-info`**, filling the template fields from **a–c** and the [appendix](#appendix-token-policy-yaml-template).

   - **e. Org-scoped sync/distribute and settings TokenPolicy allowlists (mandatory, deterministic)** — Sync, distribute, and `observability-github-settings` mint with **per-org** policy files (not the consumer client policy from **a–d**). Map the registration `config/<org-key>/` to the onboard suffix, framework/settings suffix, and Backstage engineering tree:

     | `config/<org-key>/` | Onboard policy suffix | Sync / distribute / settings suffix | Backstage engineering tree | Settings stacks (`orgs.json`) |
     |---------------------|-----------------------|-------------------------------------|----------------------------|-------------------------------|
     | `docs` | `docs` | `obs` (temporary) | Treat as `obs` until Backstage `metadata.labels.org` is `docs` | Use `obs` until a `docs` entry exists in `orgs.json` |
     | `obs` | `obs` | `obs` | `resources/github/engineering/obs/` | `resources/obs/…` |
     | `security` | `security` | `security` | `resources/github/engineering/security/` | `resources/security/…` |

     In the **same** catalog PR, validate coverage **before** merging registration:

     1. Confirm the consumer has a github-repository RRE under the mapped engineering tree (or will after this PR). Do **not** invent a Docs engineering tree or `-docs` sync/distribute/settings policies while the temporary `docs`→`obs` framework mapping applies. There is no `ALWAYS_INCLUDE_REPOS` escape hatch.
     2. Ensure these mapped policies list `elastic/<repo>`:
        - `resources/github-token-policies/token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml` (per-org onboard agent; required before Phase 2 can open consumer `CODEOWNERS` / Renovate PRs)
        - `resources/github-token-policies/token-policy-oblt-aw-sync-control-plane-dashboard-<framework-suffix>.yaml`
        - `resources/github-token-policies/token-policy-oblt-aw-distribute-client-workflow-<framework-suffix>.yaml`
        - `resources/github-token-policies/token-policy-observability-github-settings-<framework-suffix>.yaml` (the file named in settings [`orgs.json`](https://github.com/elastic/observability-github-settings/blob/main/orgs.json) `catalog-info-file`; role id is `token-policy`)
        For `docs` registrations, use onboard suffix **`docs`** and framework/settings suffix **`obs`**. For `obs` / `security`, use the matching suffix for both.
     3. If any selector is missing the repo, run `python .github/scripts/update-token-policy-obs-repositories/update_token_policy.py --org <framework-suffix>` from the catalog-info root (or append sorted selector entries) and include the refreshed files in the same catalog PR. Open **one catalog PR per org** when selectors for more than one Backstage org change.
     4. **Pinned settings selectors** — Some org settings policies keep a `repos` allowlist in `update_token_policy.py` (today the security settings policy pins a pilot list). When that pin exists, add `elastic/<repo>` to the pin **and** keep every existing entry (helper repos such as `elastic/observability-test-environments` must stay), then re-run the updater. Do not rely on the engineering-tree scan alone for a pinned policy.
     5. Do **not** treat a later weekly job or `active-repositories.json` alone as the allowlist update — registration must land with the allowlists already correct.

     Without this step, private consumers get HTTP 404 on the first post-merge sync/distribute run, and settings CI fails minting an `administration` token for branch-protection changes ([Settings token-policy selector missing](../troubleshooting/common-problems/settings-token-policy-selector-missing.md)).

3. **Merge the `elastic/catalog-info` change** — Complete review and merge (or otherwise land) the consumer TokenPolicy **and** any step **2e** selector updates on the branch **`elastic/catalog-info`** uses for production so vault and OIDC configuration are **active** before you merge **`elastic/oblt-aw`** `main` in step 4.

4. **Merge the `elastic/oblt-aw` registration pull request** — Merge the feature branch from step **1** into **`main`**. That triggers **distribute-client-workflow** and **sync-control-plane-dashboard** for the new target. New production repos do **not** wait for the next promote: the first install uses the current production pin (`pointers.current.sha` + `@v0` when set). See [distribute-client-workflow](../operations/distribute-client-workflow.md) and [release model](../operations/release-model.md).

5. **Verify the client workflow distribution pull request** — After the push to **`main`**, confirm **distribute-client-workflow** produced an install or update PR in **`elastic/<repo>`** that adds the `trigger-obs-aw-*.yml` client templates from [remote-workflow-template/obs](https://github.com/elastic/oblt-aw/tree/main/.github/remote-workflow-template/obs) ([client template index](../workflows/obs-aw-client-template.md)). For `pin-class: production`, those files match the last promote, not necessarily tip of `main`. Remove legacy `.github/workflows/oblt-aw.yml` if the PR does not already delete it.

5a. **Add consumer `CODEOWNERS` for trigger clients (mandatory)** — In **`elastic/<repo>`**, open a PR that appends (do not replace other owners) a path rule for the installed client triggers:

   - Obs org key: `/.github/workflows/trigger-obs-aw-* @elastic/observablt-ci`
   - Docs org key: `/.github/workflows/trigger-docs-aw-* @elastic/obs-docs`
   - Security org key: `/.github/workflows/trigger-security-aw-* @elastic/elastic-endpoint`

   Prefer those narrow globs. A broad `.github/workflows/trigger-*` pattern can incorrectly own unrelated workflows (for example other `trigger-*.yml` files in product repos). Confirm the team has write access on the repository so GitHub accepts the CODEOWNERS entry. Merge this before or with the distribute install PR when the default branch requires code-owner review; otherwise distribute PRs that only touch trigger clients stall waiting for a team that is not listed as owner.

5b. **Ignore distributed triggers in Renovate (when Renovate is enabled)** — If **`elastic/<repo>`** runs Renovate (repo-level `renovate.json`, `renovate.json5`, or equivalent that extends Elastic’s shared config), open a PR that adds this `packageRules` entry so Renovate does not rewrite distributed client triggers. Prefer merging this before or with the first distribute install PR. Skip this step when the repository does not use Renovate.

   ```json
   {
     "packageRules": [
       {
         "description": "Distributed oblt-aw client triggers — pins owned by distribute-client-workflow",
         "enabled": false,
         "matchFileNames": [".github/workflows/trigger-*-aw-*.yml"]
       }
     ]
   }
   ```

   Append the rule to an existing `packageRules` array when one is already present. Do **not** replace `ignorePaths` on the shared Elastic preset (that option is non-mergeable and can drop preset defaults). `# ratchet:exclude` on the `uses:` line does not stop Renovate; Elastic’s shared preset pins GitHub Action and reusable-workflow digests, which is what rewrites `@v0` / `@main` into commit SHAs on these files.

6. **Verify the Control Plane dashboard issue** — Confirm **sync-control-plane-dashboard** created or updated the open issue labeled **`oblt-aw/dashboard`** with title **`[oblt-aw] Control Plane Dashboard`** in **`elastic/<repo>`** ([sync-control-plane-dashboard](../workflows/sync-control-plane-dashboard.md), [control-plane-dashboard](../operations/control-plane-dashboard.md)).

7. **Configure Action secrets through `elastic/observability-github-secrets`** — Do **not** rely only on per-repository **Settings → Secrets** in GitHub unless your process explicitly allows it. Discover required consumer secret names via [Consumer secrets discovery](#consumer-secrets-discovery), resolve shared modules in the secrets checkout, and provision through **[`elastic/observability-github-secrets`](https://github.com/elastic/observability-github-secrets)**. If discovery returns none, **skip** this PR and record “none” (see [inventory](#pull-request-inventory-separate-concerns)).

8. **Add the Vault app as bypassers in `elastic/observability-github-settings` (mandatory)** — For every newly registered consumer repository, open a PR in **[`elastic/observability-github-settings`](https://github.com/elastic/observability-github-settings)** under **`resources/<settings-org>/branch-protections/<repo>/`** (for example `resources/obs/branch-protections/<repo>/main.tf`); follow that repo’s [CONTRIBUTING](https://github.com/elastic/observability-github-settings/blob/main/CONTRIBUTING.md) and apply process. Settings CODEOWNERS resolve per org from `orgs.json`, so a Security path should not require Obs as a required owner. Confirm step **2e** already listed the repo on `token-policy-observability-github-settings-<suffix>.yaml` before expecting settings CI to mint `administration`.

   **Scope (non-negotiable):** onboard only ensures the Vault app can bypass required reviews for automerge. **Do not** copy another repository’s stack. **Do not** add release-branch patterns, `staging`, tag rulesets, status checks, `enforce_admins`, linear history, signed commits, `require_code_owner_reviews`, `required_approving_review_count`, or any other review/protection policy. Do not invent protections the consumer does not already manage in this settings tree.

   **When the stack already exists** (directory `resources/<settings-org>/branch-protections/<repo>/` is already on the settings default branch, or this onboard PR would only update it) — **only** append [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) to `pull_request_bypassers` on **every** existing classic `github_branch_protection` that already has a `required_pull_request_reviews` block (default branch **and** any other patterns already in the stack, such as release or `staging`). Also add merge-queue Integration `bypass_actors` when step **8b** applies. **Do not** add new branch-protection resources, remove resources, or change any other attribute, status check, review setting, or file. If the Vault app is already listed on every such BP (and on merge-queue when required), open no settings change for that concern (or report already satisfied).

   **When the stack is missing** — Create only:

   1. `terragrunt.hcl` with the usual `include "root"` block (same as neighboring stacks’ include path shape—not their `main.tf` contents).
   2. `main.tf` with **one** `github_branch_protection` for the consumer’s **default branch** (`pattern` = that branch name) whose `required_pull_request_reviews` contains **only** `pull_request_bypassers` listing the Vault app (exact HCL below). Shared `data.github_repository.this` / `data.github_app.elastic-vault-github-plugin-prod` come from `root.hcl` generate blocks—do not redeclare them. Do **not** create extra patterns (`staging`, `[0-9].x`, and so on) just to place the bypasser.

   **8a. Classic branch-protection `pull_request_bypassers` (always)** — List [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) in `required_pull_request_reviews.pull_request_bypassers`. GitHub Apps cannot be CODEOWNERS; automerge mints an ephemeral Vault-app token and merges as that app when `workflow-token-policy` / `shared-token-policy` is non-empty. Without this bypasser, CODEOWNERS blocks Dependabot/Renovate, Vault-authored, and other bot dependency merges after they receive an author-aware approve (usually `github-actions[bot]`; Vault when the PR author is `github-actions[bot]`). A non-empty `workflow-token-policy` is required for `github-actions[bot]`-authored automerge PRs. Onboard does **not** turn on code-owner reviews or set approval counts—those stay whatever the consumer (or an existing settings stack) already has. On an **existing** stack, apply the Vault entry to each classic BP that already defines `required_pull_request_reviews`; skip BP resources that have no reviews block (status-check-only patterns).

   Minimum new-stack `main.tf` shape (replace `main` with the consumer default branch when it differs). **Only** these attributes—nothing else in the resource:

   ```hcl
   resource "github_branch_protection" "main" {
     pattern       = "main"
     repository_id = data.github_repository.this.node_id

     required_pull_request_reviews {
       # Vault-app automerge merges with an ephemeral installation token. Apps cannot be
       # CODEOWNERS, so allow this app to bypass required PR/CODEOWNERS reviews when it merges.
       pull_request_bypassers = [
         data.github_app.elastic-vault-github-plugin-prod.node_id,
       ]
     }
   }
   ```

   If the repository already has other `pull_request_bypassers`, **add** the Vault app to the list—do not replace existing entries.

   **8b. Ruleset `merge_queue` Integration bypass (when present)** — If **this** stack already defines a `github_repository_ruleset` with a `merge_queue` rule, also add the Vault app as an Integration `bypass_actors` entry on **that** ruleset. Classic `pull_request_bypassers` do **not** skip ruleset merge-queue enforcement; without this bypasser, automerge’s direct REST merge fails with “Changes must be made through the merge queue”. Pattern:

   ```hcl
   # Allow elastic-vault-github-plugin-prod app to bypass rules (merge queue + PR rules).
   # Required for oblt-aw automerge REST merge as the Vault app.
   bypass_actors {
     actor_id    = tonumber(data.github_app.elastic-vault-github-plugin-prod.id)
     actor_type  = "Integration"
     bypass_mode = "always"
   }
   ```

   **Add** this block alongside any existing team/role bypass actors—do not remove them. Skip **8b** when **this** stack has no `merge_queue` ruleset. Do **not** create a merge-queue ruleset just to add the bypass.

   Merge and apply the settings change before relying on [obs-aw-automerge](../workflows/obs-aw-automerge.md#codeowners-and-ephemeral-tokens) in production. Detail: [CODEOWNERS and ephemeral tokens](../workflows/obs-aw-automerge.md#codeowners-and-ephemeral-tokens).

9. **Humans — Opt workflows in or out from the Control Plane dashboard** — **Humans** complete this step in the GitHub web UI by checking or unchecking task-list checkboxes on the Control Plane dashboard issue (GitHub saves on click). Workflow enablement is **not** configured in `active-repositories.json`; it is controlled only through the **Control Plane dashboard** issue in **`elastic/<repo>`** (task-list checkboxes and `<!-- oblt-aw:<org-key>:<workflow-id> -->` markers). Read [Control Plane dashboard gating](adopting-agentic-workflows.md#control-plane-dashboard-gating-reference) and complete [steps 1–2 in *Adopting a new remote agentic workflow*](adopting-agentic-workflows.md#consumer-repositories): confirm rows exist after sync, then check or uncheck workflows to match policy; wait for a **client** run for changes to apply ([obs-aw-client-template](../workflows/obs-aw-client-template.md)).

   :::{image} ../images/control-plane-dashboard-checkboxes.png
   :alt: Control Plane dashboard Enable/Disable checkboxes after registration
   :screenshot:
   :::

   ```bash
   gh issue list --repo elastic/<repo> --label oblt-aw/dashboard --state open
   ```

## Appendix: Token policy YAML template

Validate against the current schema and reviewers in **`elastic/catalog-info`** before merging. **`<repo>`** is the slug only; **`elastic/<repo>`** is the full `owner/repo` ([convention](#convention-elastic-organization-and-repository-slug)). Apply step **2c** for **`token-policy-<12-char sha256(workflow ref base)>`**.

```yaml
# yaml-language-server: $schema=https://gist.githubusercontent.com/elasticmachine/988b80dae436cafea07d9a4a460a011d/raw/rre.schema.json
#
# Owner/org: elastic (fixed for this onboarding). <repo>: slug only.
# token-policy-<repo>-oblt-aw registers the GitHub Token Policy in Backstage.

apiVersion: backstage.io/v1alpha1
kind: Resource
metadata:
  name: token-policy-<repo>-oblt-aw
  links:
    - url: https://github.com/elastic/catalog-info/tree/main/resources/github-token-policies/token-policy-<repo>-oblt-aw.yaml
      title: Definition
      icon: github
spec:
  type: token-policy
  owner: group:observablt-ci
  implementation:
    apiVersion: github.elastic.dev/v1
    kind: TokenPolicy
    metadata:
      name: token-policy-<12-char sha256(workflow ref base)>
    spec:
      vault:
        - ci-prod
      auth:
        type: oidc
        identity_provider: github
        bound_claims:
          # Filename glob + @* so minting works on main, backport/release branches,
          # and PR merge refs. Pass this policy name explicitly to create-token.
          workflow_ref: elastic/<repo>/.github/workflows/trigger-obs-aw-*.yml@*
      cached: true
      permissionset:
        additional_permissions: {}
        selector:
          - kind: Resource
            # selector.repository is the same owner/repo string elastic/<repo>
            spec.implementation.spec.repository: elastic/<repo>
            spec.implementation.apiVersion: github.elastic.dev/v1
            spec.type: github-repository
```

Draft placeholder for `additional_permissions` (not valid YAML until substituted with the union from step **2b**):

```text
        additional_permissions:
          {{agentic-workflows-permissions}}
```

**Framework and settings token policy ids** (not consumer copy-paste). Onboard must keep each mapped org’s sync/distribute **and** settings `permissionset.selector` lists aligned with registered consumers (step **2e**). Catalog-info automation (`update-token-policy-obs-repositories`) rebuilds org-scoped selectors from `resources/github/engineering/<org>/` with `--org` (one PR per org), except when a policy entry pins an explicit `repos` allowlist. Settings consumers pass the role id from [`orgs.json`](https://github.com/elastic/observability-github-settings/blob/main/orgs.json). See [Use GitHub ephemeral tokens — Framework fixed policies](../admin-guide/use-gh-ephemeral-tokens.md#framework-fixed-policies) and [Add a new org key](../admin-guide/add-a-new-org.md).

| Workflow / context | `token-policy-…` id (explicit in YAML / `orgs.json`) |
|--------------------|-------------------------------------------------------|
| [distribute-client-workflow-obs.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/distribute-client-workflow-obs.yml) | `token-policy-b30d4481761c` |
| [distribute-client-workflow-security.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/distribute-client-workflow-security.yml) | `token-policy-63c1b5b6691c` |
| [sync-control-plane-dashboard-obs.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/sync-control-plane-dashboard-obs.yml) | `token-policy-a95a5021fec0` |
| [sync-control-plane-dashboard-security.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/sync-control-plane-dashboard-security.yml) | `token-policy-16edac196fcc` |
| Settings CI `*-obs.yml` (`token-policy-observability-github-settings-obs.yaml`) | `token-policy-dbceb32e224b` (from `orgs.json`) |
| Settings CI `*-security.yml` (`token-policy-observability-github-settings-security.yaml`) | `token-policy-6af8d3996785` (from `orgs.json`) |
| Category detector workflows (for example `obs-aw-security-injection-detector.yml`) | Consumer `shared-token-policy` from prelude when non-empty; otherwise `GITHUB_TOKEN` |
| [obs-aw-automerge.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge.yml) (ephemeral token step) | Consumer `shared-token-policy` from prelude when non-empty; otherwise `GITHUB_TOKEN` |

## Troubleshooting

Short symptom pages: [Common problems](../troubleshooting/common-problems/index.md). Registration-specific detail:

- **No install PR in the target repository** — See [Missing client template or Control Plane dashboard](../troubleshooting/common-problems/missing-client-template-or-dashboard.md) and [distribute-client-workflow](../operations/distribute-client-workflow.md): path filters, matrix outputs, and `workflow_dispatch` / `force`.
- **Distribute or trigger-only PR stuck on code-owner review** — Confirm step **5a**: `.github/CODEOWNERS` in **`elastic/<repo>`** lists the correct owning team for the installed trigger pattern (`@elastic/observablt-ci` for `trigger-obs-aw-*`, `@elastic/obs-docs` for `trigger-docs-aw-*`, or `@elastic/elastic-endpoint` for `trigger-security-aw-*`), and that team has write access. A default owner that is not the agentic-workflow team is not enough when reviews must come from CODEOWNERS for those paths.
- **Renovate pin-digests or bumps `trigger-*-aw-*.yml`** — Confirm step **5b**: the consumer Renovate config disables updates for `.github/workflows/trigger-*-aw-*.yml`. Close or revert Renovate PRs that replace `@v0` / `@main` with commit SHAs on those files; distribute owns the pin.
- **No Control Plane dashboard issue** — Confirm **`elastic/<repo>`** is in the union of per-org `active-repositories.json` files and that [sync-control-plane-dashboard](../workflows/sync-control-plane-dashboard.md) completed on **`main`**. Same common-problem page as above. If sync fails with `gh: Not Found (HTTP 404)` on a private repo, confirm `elastic/<repo>` is on the selector list for the matching org sync TokenPolicy (for example `token-policy-a95a5021fec0` for obs) (step **2e** / catalog-info automation).
- **Settings PR fails validating GitHub token administration (404)** — See [Settings token-policy selector missing](../troubleshooting/common-problems/settings-token-policy-selector-missing.md). Complete step **2e** for `token-policy-observability-github-settings-<suffix>.yaml` (and any pinned `repos` allowlist) before re-running settings CI.
- **Ephemeral token / OIDC failures** — See [create-token or OIDC failures](../troubleshooting/common-problems/create-token-or-oidc-failures.md). Confirm `bound_claims.workflow_ref` is the client trigger glob with `@*` (for example `trigger-obs-aw-*.yml@*`) and that `workflow-token-policy` matches the catalog role name; confirm **`id-token: write`** on that client’s `run-obs-aw-<event>` job ([obs-aw-client-template](../workflows/obs-aw-client-template.md)); confirm the catalog policy merged **before** merging **`elastic/oblt-aw`** registration to **`main`**. If minting fails only on release/backport branches, the catalog claim is likely still pinned to `@refs/heads/main`.
- **Automerge blocked by CODEOWNERS or required reviews** — Confirm step **8a**: [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) is in classic BP `pull_request_bypassers` for the default branch under `resources/<settings-org>/branch-protections/<repo>/` in **`elastic/observability-github-settings`**, `workflow-token-policy` is non-empty so merge uses the Vault app token, and the settings change was applied. See [obs-aw-automerge — CODEOWNERS and ephemeral tokens](../workflows/obs-aw-automerge.md#codeowners-and-ephemeral-tokens).
- **Automerge blocked by merge queue (“Changes must be made through the merge queue”)** — Confirm step **8b**: the default-branch ruleset that includes `merge_queue` lists the Vault app as an Integration `bypass_actors` entry in **`elastic/observability-github-settings`**, and the settings change was applied. Classic `pull_request_bypassers` alone do not skip ruleset merge-queue enforcement.
- **Automerge verify skips with a PR comment (`<!-- obs-aw-automerge:verify-gate -->`)** — Posted only when an effective trigger label is present and another gate fails (author, draft, fork, untrusted label actor, or missing token policy). Unlabeled PRs soft-skip quietly (Actions log only). For `association='CONTRIBUTOR'` on an org member, confirm step **2b** `members: read` — [Automerge rejects MEMBER as CONTRIBUTOR](../troubleshooting/common-problems/automerge-author-association-contributor.md).

## References

- [Distribution operation: distribute-client-workflow](../operations/distribute-client-workflow.md)
- [Sync Control Plane dashboard](../workflows/sync-control-plane-dashboard.md)
- [Multi-organization agentic workflows](../architecture/multi-org-agentic-workflows.md)
- [obs-aw-security-detector](../workflows/obs-aw-security-detector.md)
- [obs-aw-automerge — CODEOWNERS and ephemeral tokens](../workflows/obs-aw-automerge.md#codeowners-and-ephemeral-tokens)
- [`elastic/observability-github-settings`](https://github.com/elastic/observability-github-settings) ([Organization layout](https://github.com/elastic/observability-github-settings/blob/main/CONTRIBUTING.md#organization-layout))
- [Add a new org key](../admin-guide/add-a-new-org.md)
- [Adopting a new remote agentic workflow](adopting-agentic-workflows.md)
