# Workflow: `obs-aw-security-triage.yml`

## Overview

Source file: [.github/workflows/obs-aw-security-triage.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-security-triage.yml)

This reusable workflow triages security-related issues labeled `oblt-aw/detector/security` and prepares fix-ready issues for the security fixer workflow. It classifies vulnerabilities in GitHub Actions workflows and shell scripts: injection, secret management, supply chain, and least privilege—matching [docs/workflows/security-scanning-ruleset.md](security-scanning-ruleset.md) and [elastic/observability-robots#3758](https://github.com/elastic/observability-robots/issues/3758). It runs in the **caller repository** (same as the detector).

## Prerequisites

- Triggered via `workflow_call` on `issues` `labeled` when the applied label is `oblt-aw/detector/security`.

## Usage

The job `security-issue-triage` calls:

- [`./.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml) (in-repo lock, relative path; see [gh-aw-issue-triage.md](gh-aw-issue-triage.md))

The nested workflow receives **`classification-labels`** matching the security triage allowlist below.

Configured instructions define:

- classification criteria for security vulnerability issues
- labels: `oblt-aw/triage/security-injection`, `oblt-aw/triage/security-secrets`, `oblt-aw/triage/security-supply-chain`, `oblt-aw/triage/security-least-privilege`, `oblt-aw/triage/other`, `oblt-aw/triage/needs-info`
- when to set `oblt-aw/ai/fix-ready`
- required resolution plan structure: root cause, risk assessment, remediation steps, before/after examples

The nested lock workflow mints an OIDC ephemeral token when `github-token-policy` is non-empty in the same job that applies labels, so `oblt-aw/ai/fix-ready` re-triggers the fixer route.

## Configuration

Permissions:

- **Workflow default:** `contents: read`
- **Job `security-issue-triage`:** `actions: read`, `contents: read`, `discussions: write`, `issues: write`, `pull-requests: write`, `id-token: write`

## API / Interface

The wrapper passes these inputs to the lock:

- `additional-instructions`: resolved platform, framework, and consumer instructions from `aw-resolve-agentic-assets`
- `allowed-bot-users`: `inputs.shared-allowed-issue-authors-csv`, built from [allowed_issue_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_issue_authors.json)
- `classification-labels`: the security triage allowlist above plus `oblt-aw/ai/fix-ready`
- `github-token-policy`: `inputs.shared-token-policy`
- `model`: `resolved-inputs-json.model` from `apm.yml`, or `gpt-5.3-codex` when unset

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-issue-triage.lock.yml` instead of `elastic/ai-github-actions/...@main` ([#2648](https://github.com/elastic/oblt-aw/issues/2648)). Event routing, labels, and instructions are unchanged. The wrapper no longer passes `report-failure-as-issue`, because the in-repo lock turns failure issues off through [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) and does not declare that input.

**Rollback:** point the `security-issue-triage` job back at the previous upstream lock and add the failure-reporting override again:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-issue-triage.lock.yml@main
with:
  # keep the existing allowed-bot-users, classification-labels,
  # additional-instructions, github-token-policy, and model inputs
  report-failure-as-issue: false
```

Copies in `elastic/ai-github-actions` remain for other consumers; this cutover does not deprecate or remove them.

## Resolution Plan Structure

The triage agent appends a resolution plan to confirmed security issues with:

1. **Root Cause** — Vulnerable code location and pattern
2. **Risk Assessment** — Severity, impact, affected scope
3. **Remediation Steps** — Prioritized concrete changes
4. **Before / After Examples** — Vulnerable vs secure code snippets

## References

- [GitHub Actions Security Hardening](https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions)
- In-repo source: [gh-aw-issue-triage.md](gh-aw-issue-triage.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml)
- Routing rules: [docs/routing/security-routing.md](../routing/security-routing.md)
