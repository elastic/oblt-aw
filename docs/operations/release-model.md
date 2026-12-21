# Release model

**Status:** Implementation for [#1878](https://github.com/elastic/oblt-aw/issues/1878) (parent [#1879](https://github.com/elastic/oblt-aw/issues/1879)).
**Testing contract:** [agentic-workflow-testing-platform](../architecture/agentic-workflow-testing-platform.md).

## Goal

Promote framework changes safely with mandatory gating E2E, keep consumer trigger churn low (major bumps only), and support quick rollback.

## Current pins (inventory)

| Surface | Location | Pointer today |
|---------|----------|---------------|
| Distributed client triggers | `.github/remote-workflow-template/**/trigger-*-aw-*.yml` | Source tree pins `@main`; distribute substitutes the install pin from `pin-class` |
| Installed client triggers (incl. framework pins) | `.github/workflows/trigger-*-aw-*.yml` in each active repo | `development` → tip templates + `@main`; `production` → templates at `pointers.current.sha` + `tags.current` (`@v0`) once that SHA is set **and** remote `tags.current` resolves to the same SHA (tip-only template redistributes skip production until promote; tag/pointer mismatch skips even with `force`) |
| Development pins | `pin-class: development` in `config/*/active-repositories.json` | Always `@main`. `elastic/oblt-aw` must be development (live E2E consumer) |
| E2E-only schedule entry | `.github/workflows/e2e-trigger-obs-aw-schedule.yml` | Relative `./` (framework-only; not distributed) |
| Event orchestrators → routes | `obs-aw-event-*.yml` | Relative `./` (inherits caller pin) |
| Control-plane script + config checkouts | `aw-prelude.yml`, `aw-resolve-agentic-assets.yml`, `obs-aw-repo-scheduled.yml` | `job.workflow_sha` / `job.workflow_repository` (called reusable commit — scripts **and** `config/` stay on the same pin; not `github.workflow_sha` / hard-coded `main`). Production `@v0` sees new registrations/token policies only after promote (or tag retarget); development `@main` sees tip. Operator decision table (tip `main` vs pin, including Automerge fleet overlay): [When to release](../admin-guide/when-to-release.md). |
| In-repo GH-AW locks | `obs-aw-autodoc.yml`, `obs-aw-dependency-review.yml`, `obs-aw-duplicate-issue-detector.yml`, `obs-aw-estc-pr-buildkite-detective.yml` | Relative `./gh-aw-*.lock.yml` (inherits caller pin) |
| Upstream locks still in `ai-github-actions` | Other `obs-aw-*.yml` wrappers | `elastic/ai-github-actions/...@main` (until [#1876](https://github.com/elastic/oblt-aw/issues/1876)) |
| Release metadata | `config/release-pointers.json` | `current` / `next` / `previous` SHAs + semver |

**Why development stays on `@main`:** After promote, production consumers pin the moving major (`@v0`). Development repositories (including `elastic/oblt-aw`) keep consuming tip of `main` so live schedules, PR routes, and E2E that poll real client triggers catch framework regressions before the shared train promotes. Parser/CI reject any `pin-class` for `elastic/oblt-aw` other than `development`.

Initial development list (everyone else in the obs/docs active lists is production):

- `elastic/oblt-actions`
- `elastic/oblt-aw`
- `elastic/oblt-infra`
- `elastic/observability-github-secrets`
- `elastic/observability-github-settings`
- `elastic/observability-robots`
- `elastic/observability-robots-playground-public`

## Target model (hybrid)

- **Shared train (default):** one moving major tag `v0` for production `pin-class` installs while the promote train is proven. Template source stays `@main`; distribute rewrites production `uses:` pins to `tags.current` and copies production trigger **bodies** from `pointers.current.sha`. Tip-of-`main` template edits reach development immediately; production waits for promote (or registration / force, unless `tags.current` and `pointers.current.sha` mismatch — that gate refuses production installs).
- **Immutable audit tags:** `v0.x.y` created on each promote (never moved).
- **Moving ops tags:** `v0` (current), `next`, `previous`.
- **Lightweight tags only:** promote and rollback create lightweight git tags (not annotated). Consumers call nested relative reusable workflows (`uses: ./.github/workflows/...`); GitHub Actions cannot resolve those through an annotated tag pin such as `@v0`.
- **Graduation:** when the process is fully automated and testable, promote `major` → `v1.0.0`, bump templates to `@v1`, and redistribute.
- **Opt-in fine grain:** per-workflow pointers only when a route must promote independently (not implemented in the first slice; extend `release-pointers.json` when needed).

```mermaid
flowchart TB
  Merge["Merge to main\nPR CI only — no live E2E"]
  Promo["aw-release-promote\nmanual dispatch on main"]
  E2E["e2e-all on tip SHA"]
  Tags["Push tags\nvX.Y.Z immutable; vN / next / previous move"]
  Ptr["Land release-pointers.json\nVault-authored PR"]
  Rel["GitHub Release for vX.Y.Z"]
  Dist["distribute-client-workflow"]
  Dev["development → always @main"]
  Prod["production → tags.current e.g. @v0"]
  Roll["aw-release-rollback\nconfirm = rollback"]

  Merge --> Promo
  Promo --> E2E
  E2E --> Tags
  Tags --> Ptr
  Ptr --> Rel
  Rel --> Dist
  Dist --> Dev
  Dist --> Prod
  Roll -.->|retarget vN to previous| Prod
```

### Consumer churn

| Change type | Consumer action |
|-------------|-----------------|
| Patch / minor (compatible) | None for production until promote — then retarget `v0` and refresh trigger files from the promoted SHA. Development stays on tip/`@main`. |
| Major / breaking (incl. graduate to `v1`) | Bump templates to `@v1` (or next major), redistribute |

## `release-pointers.json`

Committed source of truth for the shared promote train: [`config/release-pointers.json`](https://github.com/elastic/oblt-aw/blob/main/config/release-pointers.json). Library: [`scripts/release_pointers.py`](https://github.com/elastic/oblt-aw/blob/main/scripts/release_pointers.py).

### Who writes and who reads

| Actor | Role |
|-------|------|
| `aw-release-promote` / `aw-release-rollback` | Plan pointer updates, push tags, then land the file via a Vault-authored PR (org rules block direct pushes to `main`) |
| `distribute-client-workflow` | For `pin-class: production`, while `pointers.current.sha` is empty it keeps tip/`@main`; once that SHA is set it substitutes `uses: …@<tags.current>` and installs template bodies from `pointers.current.sha` only when remote `tags.current` resolves to the same SHA. Tip-only template changes skip production installs until promote, and tag/pointer mismatch skips production installs even with `force` |
| Humans | Do **not** hand-edit on `main`. Inspect the file to see current/previous SHAs and semver |

### Schema (`schema_version: 1`)

| Key | Type | Meaning |
|-----|------|---------|
| `major` | int ≥ 0 | Production major line. First promote (all pointer SHAs empty) creates `v{major}.0.0` regardless of `release-type` |
| `notes` | string | Human comment only; not consumed by automation |
| `pointers.current` | object | Production target: `sha` (40-char hex), `semver` (`vX.Y.Z`), `updated_at` (UTC ISO) |
| `pointers.next` | object | After a normal promote, same SHA/semver as `current` (reserved for a staged “next” train later) |
| `pointers.previous` | object | Prior `current` after a promote (rollback target). After rollback, holds the displaced promote so a second rollback can undo |
| `schema_version` | int | Must be `1` |
| `tags.current` | string | Moving major tag name (`v0`, later `v1`, …). Production install pin is `@` + this value |
| `tags.next` | string | Moving ops tag name (default `next`). Must not look like semver or `vN` |
| `tags.previous` | string | Moving ops tag name (default `previous`). Same naming rules as `tags.next`; must differ from `tags.next` |

Empty `sha` / `semver` strings mean uninitialized. Partial state (some fields filled, others empty) is refused for bootstrap.

### Pointers vs tags

- **`pointers.*`** record *what* was promoted: commit SHA + immutable audit semver.
- **`tags.*`** name the *moving* git tags that force-update on promote/rollback. Immutable tags (`v0.0.1`, …) are never listed here and are never force-pushed.
- Consumers pin the moving major (`@v0`), not the immutable `vX.Y.Z`. The pointers file ties that major to a recorded SHA for operators and fail-closed checks.

### Promote update

1. Pick immutable semver: bootstrap → `v{major}.0.0`; otherwise bump from the **highest** pointer semver (`patch` / `minor` / `major`) so a rollback cannot rewind numbering.
2. Set `tags.current` to `v{new_major}`.
3. Move `previous` ← old `current`; set `current` and `next` to the gated SHA + new semver; set `major` from the new semver.
4. Push immutable tag, then force-update moving tags, **then** open/merge the pointers PR.

### Rollback update

1. Require non-empty `previous` ≠ `current`.
2. Retarget moving `tags.current` (and `next`) to the previous SHA — the **current** major tag name stays (after a major promote, rollback moves `v1`, not the prior major).
3. Swap pointers: new `current` ← old `previous`; new `previous` ← displaced `current` (so a second rollback can undo).
4. Push moving tags, then land the pointers PR (same Vault path as promote).

### Fail-closed rules (summary)

- Before a later promote/rollback: origin’s `tags.current` must match `pointers.current` (or this run’s in-flight SHA). Other mismatches are refused.
- Before opening the pointers PR: tip’s `release-pointers.json` must still match the plan-base SHA (re-dispatch if another promote/rollback landed).
- Tags publish before the pointers merge so distribute (path filter includes this file) never writes `@vN` for a tag missing on origin.
- If the pointers merge fails after tags moved: re-run the same promote or rollback; do not start a new promote until origin `vN` matches committed pointers (or that run’s in-flight SHA).

## Automation vs human gates

| Step | Mode |
|------|------|
| Merge to `main` | Automated CI (unit, functional, integration) |
| Promote (`aw-release-promote.yml`) | Manual `workflow_dispatch` on `main` with `release-type` (`patch` / `minor` / `major`); calls `e2e-all` then tags the gated SHA and creates a GitHub Release |
| Rollback (`aw-release-rollback.yml`) | Manual; confirm input must be `rollback` |
| Major bump / model or security-sensitive changes | Human review before promote |

## Promote contract

1. Dispatch `aw-release-promote.yml` **on the default branch** (`main`). GitHub’s “Use workflow from” picker cannot be limited in YAML; the guard job fails closed off the default branch, and `e2e-all` / `promote` also skip via `if: github.ref_name == default_branch` (same pattern on rollback).
2. Choose `release-type`: `patch`, `minor`, or `major`. First promote (empty current pointer) always creates `v0.0.0` from `config/release-pointers.json` `major`.
3. Workflow calls `e2e-all` with `checkout-ref` set to `github.sha` (tip of `main` at promote start). Harness/oracle code is pinned to that SHA; live routes on pilot repos (including `elastic/oblt-aw`) exercise **default-branch tip** via `@main` client pins (and relative `e2e-trigger-*` where used).
4. Before mutating tags, re-fetch and require the promote SHA is an **ancestor of** `origin/main` (or still the tip). If `main` advanced during E2E, promote **continues** and tags the gated SHA.
5. On success: create immutable `vX.Y.Z` (no force-push), move `vX` / `next` / `previous`, **push tags**, then **land** `config/release-pointers.json` via a Vault-authored PR (org Require-a-PR blocks direct pushes to `main`; approve as `GITHUB_TOKEN`, squash-merge as Vault), then create a **GitHub Release** for `vX.Y.Z` with auto-generated notes (range from the prior immutable semver when present). Tags go out before the pointers merge so distribute (path filter includes `config/release-pointers.json`) never writes production `uses: @vN` for a tag that is not on origin. If that immutable tag already points at the planned SHA (retry after a failed pointers merge), skip recreate and skip pushing it; still land pointers and moving tags. Before planning a later promote or rollback, origin’s `tags.current` must match `pointers.current` or the in-flight SHA of *this* run (retry). Any other mismatch is refused so a promote cannot record the wrong `previous`. Semver bumps from the **highest** pointer semver so rollback cannot rewind immutable numbering. Before opening the pointers PR, fail closed if tip’s `release-pointers.json` differs from the plan-base SHA (re-dispatch on current tip; do not overwrite a newer promote/rollback landing).

Standalone `e2e-all.yml` remains available for smoke without tagging (`checkout-ref` defaults to `main`). Manual `workflow_dispatch` must run from the default branch; `checkout-ref` may only be that tip or a full SHA on its history. Promote pins `github.sha` at dispatch. PR CI does not call live E2E.

## Quick rollback

| Item | Value |
|------|-------|
| Action | `aw-release-rollback.yml` on default branch only (confirm=`rollback`) |
| Effect | Retarget current `tags.current` (`vN`) + `next` to `previous` SHA; swap pointers |
| Semver after rollback | `current` shows the restored release; next promote bumps from max(pointer semvers) |
| Cross-major | After a major promote, rollback moves the **new** major tag (`v1`, …), not the prior major |
| Who | Maintainers with Actions `workflow_dispatch` on this repo |
| Recovery target | **≤ 15 minutes** when git tags and `release-pointers.json` are healthy |
| Failed pointers merge | Re-run the same rollback. Do not promote until origin `vN` matches committed pointers (or that rollback’s in-flight SHA). |
| Optional blast-radius stop | Disable routes via Control Plane dashboard ([aw-prelude](../workflows/aw-prelude.md)) |

## First promote (after this model lands)

1. Merge the release-model PR to `main` (template source still pins `@main`).
2. Dispatch `aw-release-promote` on `main` with `release-type=patch` (first run → `v0` / `v0.0.0`).
3. Merge the follow-up that classifies active repos (`pin-class`) and teaches distribute to substitute production pins. Development installs stay `@main`. Production installs stay `@main` until `pointers.current.sha` is set and remote `tags.current` resolves to that same SHA.
4. After the pointers file lands on `main`, distribute runs again (path filter includes `config/release-pointers.json`) and production consumers pick up `@v0` only when that moving tag matches the committed `pointers.current.sha` on origin.

## Scripts and workflows

| Path | Role |
|------|------|
| `.github/workflows/aw-release-promote.yml` | Promote entrypoint (calls `e2e-all`) |
| `.github/workflows/aw-release-rollback.yml` | Rollback entrypoint |
| `.github/workflows/e2e-all.yml` | Parallel leaf E2E (promote + smoke) |
| `config/release-pointers.json` | Source of truth for SHAs / semver |
| `config/release.json` | Static release-train settings (`workflow-token-policy` / `rollback-workflow-token-policy`) |
| `scripts/aw_release_merge_pointers_pr.sh` | Approve + squash-merge the pointers PR (pinned to create-pull-request head SHA) |
| `scripts/aw_release_prepare_pointers_branch.sh` | Tip vs plan-base compare; leave uncommitted pointers on the default-branch tip for create-pull-request |
| `scripts/aw_release_promote.py` | Promote CLI |
| `scripts/aw_release_rollback.py` | Rollback CLI |
| `scripts/release_pointers.py` | Library |

### Vault token policy (pointers PR)

Promote and rollback mint distinct Vault roles from [`config/release.json`](https://github.com/elastic/oblt-aw/blob/main/config/release.json) via OIDC (`elastic/oblt-actions/github/create-token`):

| Entrypoint | Config key | Role (`catalog-info`) | `bound_claims.workflow_ref` |
|------------|------------|------------------------|-----------------------------|
| `aw-release-promote.yml` | `workflow-token-policy` | `token-policy-bd2501d7d475` | `…/aw-release-promote.yml@*` |
| `aw-release-rollback.yml` | `rollback-workflow-token-policy` | `token-policy-0052d19cd01e` | `…/aw-release-rollback.yml@*` |

## References

- Issue: [#1878](https://github.com/elastic/oblt-aw/issues/1878)
- Testing platform: [agentic-workflow-testing-platform](../architecture/agentic-workflow-testing-platform.md)
- Distribution: [distribute-client-workflow](distribute-client-workflow.md)
- Client templates: [obs-aw-client-template](../workflows/obs-aw-client-template.md)
