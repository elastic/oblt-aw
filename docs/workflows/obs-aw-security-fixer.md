# Workflow: `obs-aw-security-fixer.yml`

## Overview

Source file: [.github/workflows/obs-aw-security-fixer.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-security-fixer.yml)

This reusable workflow executes issue-based fixes for security vulnerabilities. It calls the in-repo lock [`.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml) via `workflow_call` with security-specific instructions. That lock may open draft PRs that change `.github/` (including workflow YAML). Remediation scope follows the ruleset in [docs/workflows/security-scanning-ruleset.md](security-scanning-ruleset.md) and triage resolution plans.

## Prerequisites

- Triggered via `workflow_call`.
- Issue labels must include:
  - `oblt-aw/ai/fix-ready`
  - At least one of: `oblt-aw/triage/security-injection`, `oblt-aw/triage/security-secrets`, `oblt-aw/triage/security-supply-chain`, `oblt-aw/triage/security-least-privilege`

## Usage

The job `security-issue-fixer` calls:

- `./.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml` (source: [gh-aw-issue-fixer-unrestricted.md](gh-aw-issue-fixer-unrestricted.md))

Configured instructions require:

- workflow `if:` already enforced label gates — do not refuse solely because shell `gh` cannot re-check labels
- read the issue body, labels, and triage plan via GitHub MCP / `github` CLI (not shell `gh`)
- mandatory safe-output tool before finishing (`create_pull_request`, `noop`, `report_incomplete`, `missing_tool`, or `missing_data`)
- for verified remediations under `.github/` / workflow YAML, prefer `create_pull_request` over comment-only
- strict execution of triage-generated resolution plan
- **least-privilege**: grant only minimum permissions required; no over-broad scopes
- **env-indirection**: never interpolate secrets/tokens in command strings; always pass via `env:` blocks
- draft PR first, then ready-for-review after validation
- reviewer request to [elastic/observablt-ci](https://github.com/orgs/elastic/teams/observablt-ci)
- no auto-merge

`notify-no-pr` runs when the lock succeeds with an empty `created_pr_number` and comments on the **source** issue with the run URL and retry guidance. The lock imports [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md), which turns off failure meta-issues, so empty bailouts do not open a separate `[aw] … produced no safe outputs` issue. The lock has no `report-failure-as-issue` input.

The nested lock workflow mints an OIDC ephemeral token when `github-token-policy` is non-empty so pull requests and comments re-trigger downstream routes. The lock maps that input to `WORKFLOW_TOKEN_POLICY` for the shared [`ephemeral-github-token`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/ephemeral-github-token.md) fragment.

Workflow-specific prompt text (including least-privilege and env-indirection) lives in `platform-additional-instructions` on this wrapper. Shared GitHub-read/safe-output contract plus draft, review, and merge policy is composed from framework fragments under `workflows.security.inner-workflows.obs-aw-security-fixer.yml` in [`config/obs/instruction-fragment-map.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/instruction-fragment-map.json) (see [instruction fragments](../architecture/instruction-fragments.md)). Triage does not load those fixer fragments.

## Failure mode (empty safe outputs)

If the agent exits with text only and zero safe outputs, the lock may still report success with an empty `created_pr_number`. `notify-no-pr` then leaves a human-visible comment on the source issue (run URL + retry guidance). Retry by removing and re-applying `oblt-aw/ai/fix-ready` while keeping a `oblt-aw/triage/security-*` label.

## Configuration

Permissions:

- `actions: read`
- `contents: write`
- `discussions: write`
- `issues: write`
- `pull-requests: write`
- `id-token: write`

## API / Interface

`workflow_call` contract:

The wrapper maps these inputs onto the lock:

- `allowed-bot-users` — from `shared-allowed-issue-authors-csv` (ingress builds it from [allowed_issue_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_issue_authors.json)); feeds `on.bots` and the GitHub MCP `trusted-users` list
- `additional-instructions` — from `resolved-additional-instructions`
- `model` — from `resolved-inputs-json.model`, falling back to `gpt-5.3-codex`
- `github-token-policy` — from `shared-token-policy`

## Cutover and rollback

**Cutover:** the `security-issue-fixer` job `uses` relative `./.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml` (inherits the caller pin) instead of `elastic/ai-github-actions/...@main`. Labels, event routing, and the Control Plane dashboard id are unchanged. The in-repo lock keeps the upstream unrestricted contract: `create-pull-request` excludes `.github/` from dot-folder protection, PRs open as drafts, and the prompt imports `workflow-edit-allowed.md` instead of `workflow-edit-guardrails.md`.

Differences from the upstream lock:

- `draft-prs`, `messages-footer`, and `report-failure-as-issue` inputs are gone. PRs are always drafts (the upstream default), the footer comes from the in-repo `messages-footer` fragment, and failure reporting comes from `obs-defaults`.
- `model` defaults to `gpt-5.3-codex` from `obs-defaults`, and the wrapper forwards the APM override.

**Rollback:** point the wrapper job back at the upstream lock and restore `report-failure-as-issue: false`, because the report-failure validator checks it for upstream locks:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml@main
with:
  allowed-bot-users: ${{ inputs.shared-allowed-issue-authors-csv }}
  additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
  github-token-policy: ${{ inputs.shared-token-policy }}
  report-failure-as-issue: false
```

Drop the `model` input on rollback; the upstream lock declares it, but the previous wrapper did not forward it. The copy in `elastic/ai-github-actions` stays for other consumers; this cutover does not deprecate or remove it.

**Integration (no live model):** wiring checks for wrapper → lock inputs and the compiled `.github/` exclude live in [`tests/integration/test_security_fixer.py`](https://github.com/elastic/oblt-aw/blob/main/tests/integration/test_security_fixer.py).

## References

- Routing rules: [docs/routing/security-routing.md](../routing/security-routing.md)
- Security scanning ruleset: [docs/workflows/security-scanning-ruleset.md](security-scanning-ruleset.md)
- In-repo source: [`.github/workflows/gh-aw-issue-fixer-unrestricted.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.md)
- In-repo lock: [`.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml), introduced in [elastic/ai-github-actions#2038](https://github.com/elastic/ai-github-actions/pull/2038)
- Hardening follow-up: https://github.com/elastic/oblt-aw/issues/1855
