# Workflow: `gh-aw-onboard-repository`

## Overview

Source: [.github/workflows/gh-aw-onboard-repository.md](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-onboard-repository.md)
Generated lock: [.github/workflows/gh-aw-onboard-repository.lock.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-onboard-repository.lock.yml)

In-repo GitHub Agentic Workflow that onboards a consumer repository when an issue in **`elastic/oblt-aw`** carries the label **`oblt-aw/onboard/repository`**.

This workflow is **not** part of the consumer agentic catalog:

- Not listed in `config/<org-key>/workflow-registry.json`
- Not distributed via client `trigger-*` templates
- Not shown on the Control Plane dashboard
- Not named `obs-aw-*` or `docs-aw-*`

## Prerequisites

- Issue created from [.github/ISSUE_TEMPLATE/onboard-repository.yml](https://github.com/elastic/oblt-aw/blob/main/.github/ISSUE_TEMPLATE/onboard-repository.yml) (or otherwise labeled `oblt-aw/onboard/repository`).
- Actor must have **`write`** (or `maintain` / `admin`) on `elastic/oblt-aw`. Lower roles can open issues but cannot apply the form label or pass the workflow role gate.
- Catalog TokenPolicy from [`config/onboard-repository.json`](https://github.com/elastic/oblt-aw/blob/main/config/onboard-repository.json) (`workflow-token-policy`) active for `elastic/oblt-aw/.github/workflows/gh-aw-onboard-repository.lock.yml` (see companion catalog-info PR). The workflow imports generic `gh-aw-fragments/ephemeral-github-token.md` and sets `WORKFLOW_TOKEN_POLICY_CONFIG=config/onboard-repository.json` (same pattern as E2E + `config/e2e.json`). That fragment resolves the policy and mints via `elastic/oblt-actions/github/create-token@v1` in activation/agent/safe_outputs jobs (not conclusion). Source frontmatter prefers `steps.create-token.outputs.token` before secrets for checkout/tools tokens, while safe-outputs `github-token` is secrets-only (`secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN`) because conclusion shares that expression and cannot mint `create-token`. `make compile-aw` still runs `scripts/wire_ephemeral_token.py` to wire minted tokens into eligible compiler-emitted env bindings and `id-token: write` on minting jobs.

## Usage

Triggers:

- `issues` `labeled` when the label is `oblt-aw/onboard/repository` (issue forms apply the label after create and emit this event) — **Phase 1**
- `issues` `edited` when the issue still has that label (human or `onboard-phase2-ready` checks Phase 2) — **Phase 2** or no-op when nothing to do
- `repository_dispatch` type `oblt-aw-onboard-phase2` from [`onboard-phase2-ready`](onboard-phase2-ready.md) (`client_payload.issue_number`) — **Phase 2** after the poller checks Phase 2 (App actors cannot reliably pass the issues `edited` collaborator check)

There is **no** `workflow_dispatch` path and **no** catalog-info merge bridge: Phase 2 auto-start lives in `elastic/oblt-aw` (`onboard-phase2-ready`). After Phase 1 opens the catalog-info PR, safe_outputs arms `oblt-aw/onboard/awaiting-catalog` and dispatches `oblt-aw-onboard-watch-catalog`. Catalog merge ≠ Vault-ready; the onboard host still polls Vault after Phase 2 is checked.

### Two phases

| Phase | How it starts | What the agent opens |
|-------|---------------|----------------------|
| **1 — Catalog** | Phase 1 checkbox is checked on submit; label applied | `elastic/catalog-info` only (consumer TokenPolicy, step **2e** allowlists, **onboard agent TokenPolicy selector**); host arms awaiting-catalog |
| **2 — Remaining PRs** | `onboard-phase2-ready` for armed issues when Phase 1 selectors are on catalog-info `main` (or a human checks Phase 2) | Registration, settings, secrets (when needed), consumer `CODEOWNERS`, Renovate ignore (when enabled) |

If Phase 2 is checked while required Phase 1 TokenPolicy selectors still omit the consumer on `catalog-info` default branch, **or** Vault cannot yet mint an onboard-agent token that can read the consumer, a **host** step aborts: it unchecks Phase 2 on the latest issue body, comments why, and re-arms `oblt-aw/onboard/awaiting-catalog` so `onboard-phase2-ready` can retry. The host remints the **onboard agent** TokenPolicy (the Phase 1 policy) and probes consumer access — not the poller schedule TokenPolicy. The agent does not rewrite the issue body.

Behavior:

1. Add a 👀 reaction on the triggering issue as soon as pre-activation runs (`on.reaction: eyes`), so the requester can see the agent started.
2. Read the triggering issue via GitHub MCP and parse **repository** (`elastic/<repo>`), **org key** (`docs` / `obs` / `security`), and phase checkboxes. Source sets `tools.github.min-integrity: none` (temporary DIFC workaround so human-authored onboard issues are readable under the default `approved` floor).
3. Follow [Registering resources](../onboarding/registering-a-repository.md) ([pull request inventory](../onboarding/registering-a-repository.md#pull-request-inventory-separate-concerns), [consumer secrets discovery](../onboarding/registering-a-repository.md#consumer-secrets-discovery), [automation contract](../onboarding/registering-a-repository.md#automation-contract-gh-aw-onboard-repository), steps including **2e** and onboard TokenPolicy selector, appendix).
4. Before opening PRs, search for existing open PRs with title-prefix `[oblt-aw][onboard]` for that repository; map them to inventory concerns. Do not duplicate covered concerns; **gap-fill** missing ones for the **active phase only**.
5. Open up to seven **normal (non-draft)** PRs across both phases (phase-scoped; catalog may split into consumer TokenPolicy + allowlist gap-fill). Do not merge them. Host steps parse the issue, enforce the Phase 2 catalog + Vault gate, and (when the gate passes) check out `elastic/<repo>` into `repos/consumer` without embedding the token in the remote URL (`continue-on-error` so a soft-failed checkout does not fail the job).
6. Comment with required content (parsed inputs, phase, PR checklist, next step) in **valid Markdown** — real newlines; full PR URLs or `#aw_…` rewrite. Heading wording is not fixed.

User-facing steps: [Onboard a repository](../user-guide/onboard-a-repository.md).

## Configuration

Permissions (source intent; lock expands job-level scopes):

- Workflow: `id-token: write` for OIDC `create-token`; agent reads contents/issues/pull-requests; Copilot requests.
- Safe outputs create comments and pull requests with the minted Vault-app token (policy id from `config/onboard-repository.json`). Phase 2 abort uncheck is host-owned (not a safe-output).
- GitHub MCP/DIFC read allowlist is platform repos at compile time; MCP is patched at runtime to platform plus the consumer parsed from the issue (not `elastic/*`). `create-pull-request` uses the same run-scoped allowlist.

Safe outputs:

- `add-comment` (issue)
- `create-pull-request` with `draft: false`, `max: 7`, `auto-close-issue: false`, run-scoped `allowed-repos` (platform + parsed consumer)

Concurrency uses `cancel-in-progress: false` so a host Phase 2 abort uncheck (which emits `edited`) does not cancel the abort run.

`make compile-aw` runs `scripts/patch_aw_onboard_edited_label.py` so job `if:` conditions require **exact** label membership for `oblt-aw/onboard/repository` on `edited` (gh-aw’s `names` filter is labeled-only; do not use `join`+substring `contains`). A host step fails closed as defense in depth. It also runs `scripts/patch_aw_onboard_arm_phase2.py` so safe_outputs arms the Phase 2 catalog watcher after Phase 1.

## Related exclusions

Generic catalog routes skip onboard issues so they do not compete with this agent on `elastic/oblt-aw`:

- `obs-aw-issue-triage` and `obs-aw-duplicate-issue-detector` on `issues` `opened` when the title starts with `[onboard]` **or** the issue has label `oblt-aw/onboard/repository` (title covers the form create race before the label event).
- `obs-aw-issue-fixer` and `obs-aw-mention-in-issue` on `issue_comment` under the same title/label guards.

## References

- [Onboard a repository (user guide)](../user-guide/onboard-a-repository.md)
- [Registering resources](../onboarding/registering-a-repository.md)
- [Compiler upgrade / compile](compiler-upgrade.md) — `make compile-aw-check` regenerates the lock file
