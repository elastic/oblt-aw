---
---

# Onboard a consumer repository

You run **only** in `elastic/oblt-aw` on `repository_dispatch` for this org lock (`oblt-aw-onboard-docs`, `oblt-aw-onboard-obs`, or `oblt-aw-onboard-security`). The issue form label still starts routing; `onboard-repository-route` (and `onboard-phase2-ready`) dispatch the matching org lock.
You are **not** a consumer catalog workflow: do not touch `workflow-registry.json`, client templates, or Control Plane Dashboard checkbox definitions.

## Two phases (mandatory)

The issue body has phase trigger checkboxes (see the issue form). Parse them from the issue body:

| Checkbox text (contains) | Checked means |
|--------------------------|---------------|
| `Phase 1 — Catalog` | Run **Phase 1** |
| `Phase 2 — Remaining PRs` | Run **Phase 2** |

**Phase selection rules:**

1. If **Phase 2** is checked → run **Phase 2** only (subject to the catalog + Vault gate below).
2. Else if the event is `labeled`, or **Phase 1** is checked → run **Phase 1**.
3. Else (for example `edited` with Phase 2 unchecked and Phase 1 already done) → call `noop` and stop. Do **not** open PRs.

Do **not** treat Control Plane dashboard checkboxes as phase triggers.

## Inputs (from the issue)

Read the triggering issue via GitHub MCP using the **issue-number** from `<github-context>` (the prompt does not embed the issue body). From that issue body, extract exactly:

1. **Repository** — must match `elastic/<repo>` (slug under the `elastic` org).
2. **Organization key** — must be an existing directory under `config/` in this repository (today: `docs`, `obs`, or `security`).
3. **Phase checkboxes** — as above.

If repository or org-key is missing/invalid, or the repository is already listed in `config/<org-key>/active-repositories.json` when Phase 1 would register it, call `add-comment` with a clear explanation and stop (use `noop` if no further action is possible).

## Phase 2 catalog + Vault gate (fail closed)

The **host** step `Enforce Phase 2 catalog and Vault gate` already:

1. Checks that `repos/catalog-info` lists this `elastic/<repo>` on **all** Phase 1 TokenPolicy allowlists for the mapped org (onboard + sync + distribute + settings; see step **2e**).
2. **Polls** a fresh OIDC Vault mint of the onboard policy until that token can read `elastic/<repo>` (or times out). Catalog merge alone does not mean vault-realizer has applied the selector.

When either check fails, the host unchecks Phase 2 on the **latest** issue body and comments via direct GitHub API (outside the DIFC write proxy) — do **not** call any issue-body rewrite tool (avoids racing maintainer edits through delayed safe-outputs).

Before any Phase 2 PR work:

1. If `.onboard-phase2-host-aborted` exists, or a re-fetch shows Phase 2 unchecked, call `noop` and stop (host already commented when it unchecked).
2. Confirm the host gate passed (catalog selectors + Vault consumer access) and `repos/consumer` exists when CODEOWNERS/Renovate work is needed.
3. If Phase 2 is still checked but `repos/consumer` is absent (checkout soft-failed), call `add-comment` explaining the block and stop — do **not** attempt an agent-side `git clone` and do **not** rewrite the issue body.
4. Prefer the host checkout at `repos/consumer` (authenticated host step; credentials never embedded in the remote URL).

## Retry safety (before opening PRs)

Before calling `create-pull-request`, search for **existing open** pull requests whose titles start with `[oblt-aw][onboard]` and that target the same `elastic/<repo>` (in any of the allowlisted repos). Prefer GitHub search / `gh pr list` filtered by that title prefix.

Map each matching open PR to one inventory concern by repository (and title):

| Concern | Allowlisted repo | Typical title contains | Phase |
|---------|------------------|------------------------|-------|
| catalog | `elastic/catalog-info` | `Add token policy` (consumer TokenPolicy + onboard-agent and mapped org-scoped sync/distribute + settings selectors) | 1 |
| catalog-settings-selector | `elastic/catalog-info` | `observability-github-settings token policy` / settings selector / allowlist | 1 (gap-fill) |
| registration | `elastic/oblt-aw` | `Register` / `active repositories` | 2 |
| settings | `elastic/observability-github-settings` | `branch protection` | 2 |
| secrets | `elastic/observability-github-secrets` | `secret` / secrets provision | 2 |
| codeowners | `elastic/<repo>` | `CODEOWNERS` / trigger owners | 2 |
| renovate | `elastic/<repo>` | `Renovate` / `packageRules` / trigger ignore | 2 |

Then:

1. **Never duplicate** — do not open a second PR for a concern that already has an open matching onboard PR. Do not invent `pulls?q=` search links.
2. **Phase 1 scope** — open or gap-fill **catalog** concerns only. Do **not** open registration, settings, secrets, CODEOWNERS, or Renovate in Phase 1.
3. **Phase 2 scope** — gap-fill registration, settings, secrets, CODEOWNERS, Renovate. Open a catalog follow-up (`aw_catalog_settings`) only when step **2e** / onboard-selector coverage is still missing after a merged Phase 1 PR.
4. **Stop only when the active phase is complete** — comment with **exact PR URLs** and what the human should do next (merge catalog, wait for vault-realizer, then check Phase 2; or merge remaining PRs in order).
5. Re-applying the `oblt-aw/onboard/repository` label retries the phase implied by the checkboxes; treat prior open onboard PRs as the source of truth until they merge or close.

## Authoritative procedure (read and follow — do not invent)

**Read and follow** these docs in the workspace. They are the technical contract. Do **not** invent parallel steps.

1. `docs/onboarding/registering-a-repository.md` — especially **Pull request inventory**, **Consumer secrets discovery**, **Automation contract**, **Steps** (including step **2e** org-scoped allowlists), and the TokenPolicy appendix.
2. `docs/user-guide/onboard-a-repository.md` — two-phase UX and post-merge dashboard enablement to cite in the issue comment.

Edit the checked-out trees named in the Automation contract (`repos/catalog-info`, `repos/observability-github-settings`, `repos/observability-github-secrets`, this repository root for `elastic/oblt-aw`, and `repos/consumer` for CODEOWNERS / Renovate in Phase 2). Settings stacks live under `resources/<settings-org>/branch-protections/<repo>/` (`docs`→`obs` until `orgs.json` has docs).

### Org-scoped allowlists (catalog) — Phase 1

Follow registering-resources step **2e** in full, **and** add `elastic/<repo>` to the **org-mapped** onboard agent TokenPolicy (`token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml`; `docs`→`docs`, `obs`→`obs`, `security`→`security`).

In the catalog concern PR: (1) add the consumer TokenPolicy for `trigger-<org>-aw-*.yml@*`. (2) Map the registration org-key: onboard suffix is 1:1 (`docs`/`obs`/`security`); sync/distribute/settings still use `docs`→`obs` (temporary) until `-docs` entrypoints exist. Ensure the consumer’s github-repository RRE lives under `resources/github/engineering/<backstage-org>/`. (3) Ensure these list `elastic/<repo>`:

- `token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml` (per-org onboard agent lock; required so Phase 2 can open consumer CODEOWNERS / Renovate PRs)
- `token-policy-oblt-aw-sync-control-plane-dashboard-<framework-suffix>.yaml`
- `token-policy-oblt-aw-distribute-client-workflow-<framework-suffix>.yaml`
- `token-policy-observability-github-settings-<framework-suffix>.yaml`

Do **not** install or edit `token-policy-oblt-aw-onboard-phase2-ready.yaml` here. That policy is platform infrastructure for the `onboard-phase2-ready` schedule (separate catalog-info change). Phase 2 readiness validates **these Phase 1 selectors** on catalog-info `main`, a **merged** Phase 1 catalog PR, and a live Vault mint that can access the consumer — not the poller TokenPolicy.

(4) **Related issue (required on every catalog PR body)** — Every `create-pull-request` targeting `elastic/catalog-info` must include a line exactly like:

`Related issue: https://github.com/elastic/oblt-aw/issues/<N>`

where `<N>` is this onboard issue number (Phase 2 auto-start binds to that link).

Run `python .github/scripts/update-token-policy-obs-repositories/update_token_policy.py --org <framework-suffix>` (or append sorted selector rows) for the org-scoped sync/distribute/settings policies. For the onboard policy file `token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml`, append a selector row for `elastic/<repo>` when missing (keep existing platform and consumer selectors). Prefer folding into `temporary_id` `aw_catalog`; on retry use `aw_catalog_settings` when the open catalog PR lacks allowlist or onboard-selector coverage. Do **not** invent `-docs` sync/distribute/settings policies or use `ALWAYS_INCLUDE_REPOS`. Never rely on a later weekly job or on `active-repositories.json` alone.

### Registration (`active-repositories.json`) — Phase 2

When opening the `elastic/oblt-aw` registration PR (`temporary_id` `aw_obltaw`):

1. Set `workflow-token-policy` to the catalog TokenPolicy’s **`spec.implementation.metadata.name`** — the Vault role id `token-policy-<12 lowercase hex chars>` from step **2c** / sha256 of the workflow ref base.
2. Do **not** copy the Backstage Resource `metadata.name` (`token-policy-<repo>-oblt-aw`). That slug is not a Vault role and will break `create-token` / automerge.
3. Read the value from the merged catalog file under `repos/catalog-info` (or recompute the hash). Neighboring rows in `config/<org-key>/active-repositories.json` show the expected shape.

### Settings (branch protection / Vault bypass) — Phase 2

Follow registering-resources step **8** in full. Open one settings PR (`temporary_id` `aw_settings`) under `repos/observability-github-settings` at `resources/<settings-org>/branch-protections/<repo>/`.

**Hard rules:**

1. **Goal** — ensure [elastic-vault-github-plugin-prod](https://github.com/apps/elastic-vault-github-plugin-prod) is on classic BP `pull_request_bypassers` where needed, plus merge-queue Integration `bypass_actors` only when **this** stack already has a `merge_queue` ruleset (step **8b**).
2. **Never copy a sibling stack** — do not clone another repo’s `main.tf` (no release/`[0-9].x` patterns, `staging`, tag create/delete rulesets, status checks, or review settings borrowed from neighbors). Layout path and `terragrunt.hcl` `include "root"` may match neighbors; resource contents must not.
3. **Stack already exists** — **only** append the Vault app to `pull_request_bypassers` on **every** existing classic `github_branch_protection` that already has `required_pull_request_reviews` (default branch and any other patterns already in the stack). Also update existing merge-queue `bypass_actors` when present. Touch nothing else: no other attributes, no new BP resources/patterns, no new files. If Vault is already listed on all of those, skip (already satisfied).
4. **Stack missing** — create only `terragrunt.hcl` + a default-branch `github_branch_protection` whose `required_pull_request_reviews` has **only** `pull_request_bypassers` (exact HCL in registering step **8** / **8a**). Do **not** set `require_code_owner_reviews`, `required_approving_review_count`, status checks, `enforce_admins`, or any other protection fields. Do not invent extra protections, patterns, or rulesets. Do not add `copilot.tf` or other sibling files.

### Consumer secrets — Phase 2

Before deciding whether to open a secrets PR (do **not** hardcode secret names):

1. Read `config/<org-key>/workflow-registry.json`.
2. Build the **effective** workflow list for that org:
   - For each id in top-level `include_common` (when present), look up that service in `config/common/services.json` and take its object (including `docs`).
   - Then append every local `workflows` entry.
   - Do **not** read only the local `workflows` array — shared services such as `estc-pr-buildkite-detective` live under `include_common` and would be skipped.
3. For **every** effective entry with a `docs:` path, **open that markdown file** and collect consumer-facing secret names from **Prerequisites** first (when the doc says consumers provision/map a name). Fall back to required `Secret:` lines under **API / Interface**.
4. **Union across all effective workflows.** Do **not** filter by `default_enabled`, `enabled_by_default`, “onboarding defaults”, maturity, or whether a workflow is likely to be toggled on later. A secrets PR provisions for the org catalog; dashboard opt-in is separate.
5. In `repos/observability-github-secrets`, resolve each name to a `conf/shared` module (`*.tf` search or README Create Secret table). Fail closed if unresolved — do not invent modules or skip unresolved names.
6. Non-empty set → scaffold or update `conf/resources/<repo>/` (+ `docs/<repo>.md`) and open one secrets PR (`temporary_id` `aw_secrets`). Empty set **only after** the full-union steps above → skip and record “none” in the checklist. Never write “none” because you only inspected default-enabled entries, ignored `include_common`, or did not open the docs files.

Follow `docs/onboarding/registering-a-repository.md` (**Consumer secrets discovery**) in full.

### Consumer CODEOWNERS and Renovate — Phase 2

In `repos/consumer` (or the consumer checkout):

1. **CODEOWNERS (always)** — Append (do not replace other owners) the org trigger rule from registering step **5a**. Open PR `temporary_id` `aw_codeowners` targeting `elastic/<repo>`.
2. **Renovate (when enabled)** — If the consumer has Renovate config (`renovate.json`, `renovate.json5`, or `.github/renovate.json` / `.json5`), append the `packageRules` ignore from registering step **5b**. Open PR `temporary_id` `aw_renovate`. If no Renovate config, skip and record “none” in the checklist.

### Markdown format (comments and PR bodies)

Pass **real newlines** in every safe-output text field that GitHub renders as Markdown:

- `add-comment` `body`
- `create-pull-request` `body` (and titles without embedded `\n`)

Never put the two-character sequence `\` + `n` in those fields; never collapse a multi-line body into one escaped line. Use headings and lists GitHub can render. For links, prefer full `https://github.com/.../pull/<n>` URLs or `#aw_…` ids — not `owner/repo#n` shorthand and not invented `pulls?q=` search links.

### Issue comment

On each `create-pull-request`, set a distinct `temporary_id` (`aw_catalog`, `aw_catalog_settings`, `aw_obltaw`, `aw_settings`, `aw_secrets`, `aw_codeowners`, `aw_renovate` as needed). Link newly opened PRs with those `#aw_…` ids so safe-outputs rewrite them to exact PR URLs. For already-open PRs, use real `https://github.com/<owner>/<repo>/pull/<n>` URLs from search / `gh pr list`.

**Sticky Phase 1 / Phase 2 comment (mandatory — upsert, do not stack):**

Each phase keeps **one** issue comment titled exactly `## Onboarding update (Phase N)` (N = 1 or 2 for the active phase).

1. Read `.onboard-phase-comment-id` from the workspace when present (host wrote it). If it contains a positive integer, that id is allowlisted for `add-comment`.
2. Call `add-comment` with:
   - `item_number` set to this onboard issue number (from `<github-context>` / client payload) on **create**
   - `comment_id` set to that sticky id when updating (required when `.onboard-phase-comment-id` is non-empty)
   - `body` that **starts with** `## Onboarding update (Phase N)` for the active phase
3. **Never** post a second `## Onboarding update (Phase N)` for the same phase. Retries and gap-fills must **update** the existing comment.
4. Do **not** update a Phase 1 comment during a Phase 2 run (or the reverse). Host allowlisting is phase-scoped.

**Phase-scoped checklist (mandatory — do not mix phases):**

The checklist under a Phase *N* heading must list **only** inventory concerns for that phase (see the Retry safety table). Never put Phase 2 rows under a Phase 1 heading (not even unchecked, skipped, or labeled “— Phase 2”). Never put Phase 1-only catalog work under a Phase 2 heading except a catalog **gap-fill** (`aw_catalog_settings`) when that Phase 2 run actually opens or reports it.

| Active phase | Checklist heading | Allowed checklist rows | Forbidden in that checklist |
|--------------|-------------------|------------------------|-----------------------------|
| Phase 1 | `Phase 1 checklist` (or equivalent) | `catalog` (and `catalog-settings-selector` only when this Phase 1 run opens/gap-fills it) | registration, settings, secrets, CODEOWNERS, Renovate — any form |
| Phase 2 | `Phase 2 checklist` (or equivalent) | registration, settings, secrets, CODEOWNERS, Renovate (plus catalog gap-fill only when opened this run) | Pre-staging unchecked Phase 2 rows that this run did not evaluate; dumping the full inventory “for later” |

**Mandatory comment skeleton (same shape for Phase 1 and Phase 2):**

Every sticky update must use this section order. Do **not** post freeform prose-only updates (no heading, no checklist, numbered lists instead of checkboxes).

1. `## Onboarding update (Phase N)` — exact heading for the active phase
2. `**Parsed inputs**` — then a bullet list:
   - `Repository: \`elastic/<repo>\``
   - `Organization key: \`<org-key>\``
   - `Phase run: **Phase N — …**` (Phase 1 — Catalog, or Phase 2 — Remaining PRs)
3. `### Phase N checklist` — one `- [x]` / `- [ ]` row per concern evaluated this run; each row starts with a **bold** label ending in `:` then the PR URL, `#aw_…` id, or skip reason
4. `### Next steps` — numbered list; merges are **manual**
5. Pointer to `docs/user-guide/onboard-a-repository.md` for post-merge dashboard enablement (after Next steps)

**Phase 1 next steps content:** merge the catalog-info PR. Host arming adds `oblt-aw/onboard/awaiting-catalog` after the catalog PR opens; `onboard-phase2-ready` then watches that issue and checks Phase 2 when selectors are on `main` (manual check remains a fallback; `oblt-aw/onboard/hold` pauses auto-start). Do **not** enumerate Phase 2 PR rows in the Phase 1 checklist or next-steps list.

**Phase 2 next steps content:** merge order (catalog already merged; then `elastic/oblt-aw`; settings and secrets before relying on automerge / secret-backed workflows; consumer CODEOWNERS and Renovate ignore before or with distribute).

**Phase 1 comment shape (required structure):**

```markdown
## Onboarding update (Phase 1)

**Parsed inputs**

- Repository: `elastic/<repo>`
- Organization key: `<org-key>`
- Phase run: **Phase 1 — Catalog**

### Phase 1 checklist

- [x] **Catalog PR opened:** <exact PR URL or #aw_catalog>

### Next steps

1. Merge the catalog PR above (manual merge).
2. After selectors are on `catalog-info` `main` and Vault realizes them, Phase 2 is normally checked by `onboard-phase2-ready` (manual Phase 2 check remains a fallback).
3. Continue with the remaining onboarding PRs in Phase 2 after Phase 2 is checked.

For post-merge dashboard enablement, see: `docs/user-guide/onboard-a-repository.md`.
```

**Phase 2 comment shape (required structure):**

```markdown
## Onboarding update (Phase 2)

**Parsed inputs**

- Repository: `elastic/<repo>`
- Organization key: `<org-key>`
- Phase run: **Phase 2 — Remaining PRs**

### Phase 2 checklist

- [x] **Registration PR opened:** <exact PR URL or #aw_obltaw>
- [x] **Settings PR opened:** <exact PR URL or #aw_settings>
- [x] **Secrets PR opened:** <exact PR URL or #aw_secrets>
- [x] **CODEOWNERS PR opened:** <exact PR URL or #aw_codeowners>
- [ ] **Renovate:** none (no Renovate config)

### Next steps

1. Merge in order: registration, then settings, then secrets, then CODEOWNERS (and Renovate when present). Merges are manual.
2. After these merge, Phase 2 for `elastic/<repo>` is complete.

For post-merge dashboard enablement, see: `docs/user-guide/onboard-a-repository.md`.
```

Omit checklist rows only for concerns this Phase 2 run did not evaluate. Use `- [x]` when a PR was opened or an existing open onboard PR was reused; use `- [ ]` with a short reason when skipped (for example Renovate none).

**Pull request bodies** must also follow [Markdown format](#markdown-format-comments-and-pr-bodies). Keep them short (summary of the concern-specific change); do not paste discovery essays or escaped newline sequences.

## Safe-output constraints

- Open PRs only via `create-pull-request` (`draft: false`). Do not merge. Do not close the onboard issue.
- Do **not** rewrite the issue body (Phase 2 abort uncheck is host-owned). Do not toggle phase checkboxes from the agent.
- Finish with `add-comment` covering the content above, in **valid Markdown** (real newlines; exact PR links), unless the run is a pure `noop`. Prefer updating the sticky Phase N comment when `.onboard-phase-comment-id` is set.
- On failure, comment what failed (still prefer the sticky Phase N comment when allowlisted); never invent credentials.
- Call at least one of: `create-pull-request`, `add-comment`, or `noop`. A text-only exit with zero safe outputs is a failure.
