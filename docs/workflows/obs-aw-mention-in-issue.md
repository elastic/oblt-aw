# Workflow: `obs-aw-mention-in-issue.yml`

## Overview

Source file: `.github/workflows/obs-aw-mention-in-issue.yml`

Reusable wrapper that calls the Observability-owned, in-repo mention-in-issue lock. The client template `trigger-obs-aw-mention-in-issue.yml` calls this workflow on `issue_comment` events when prelude allows `obs:mention-in-issue`.

## Prerequisites

- Triggered via `workflow_call` from `trigger-obs-aw-mention-in-issue.yml` client templates.

## Usage

Ingress routes here when:

- `github.event_name == 'issue_comment'` and `github.event.action == 'created'`, and
- `github.event.issue.pull_request == null` (the comment is on an issue, not a PR), and
- `startsWith(github.event.comment.body, '/ai')`, and
- comment does not start with `/ai implement` (reserved for the generic issue-fixer route), and
- `github.event.comment.author_association` is one of `OWNER`, `MEMBER`, or `COLLABORATOR`, and
- issue is not an onboard-repository issue (title does not start with `[onboard]` and label `oblt-aw/onboard/repository` is absent), and
- Control Plane dashboard gate passes for registry id `mention-in-issue` (`enabled-workflows` contains `obs:mention-in-issue`).

Comment prefix, author-association, and onboard exclusions are enforced in `obs-aw-mention-in-issue.yml` after prelude.

The job `mention-in-issue` calls the relative in-repo lock:

```yaml
uses: ./.github/workflows/gh-aw-mention-in-issue.lock.yml
```

Edit the GH-AW source [`.github/workflows/gh-aw-mention-in-issue.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.md), then run `make compile-aw-check`. Do not hand-edit the lock. See [Mention in Issue source](gh-aw-mention-in-issue.md).

The wrapper forwards:

- `additional-instructions` from consumer APM (`resolved-additional-instructions`).
- `model` from APM `inputs.model` when set; otherwise `gpt-5.3-codex` (framework default from `obs-defaults`).
- `setup-commands` from APM setup commands (newline-joined).

Draft PRs, the oblt-aw comment footer, the `github-actions[bot]` bot allowlist, and failure-issue suppression are set on the in-repo lock through shared fragments and `obs-defaults`. The wrapper no longer passes `report-failure-as-issue`.

## Troubleshooting

- A `/ai` comment from non-collaborators (for example, `CONTRIBUTOR`, `NONE`, or `FIRST_TIMER`) will not route to `obs-aw-mention-in-issue` because ingress blocks author associations outside `OWNER`/`MEMBER`/`COLLABORATOR`. Broader run failures: [Troubleshooting](../troubleshooting/index.md).

## Configuration

Permissions:

- `actions: read`
- `contents: write`
- `copilot-requests: write`
- `discussions: write`
- `id-token: write` (the gh-aw v1.3.x lock declares it for activation and OIDC)
- `issues: write`
- `pull-requests: write`

## API / Interface

`workflow_call` contract: the shared prelude inputs (`shared-proceed`, `shared-allowed-pr-authors-json`, `shared-allowed-pr-authors-csv`, `shared-allowed-issue-authors-json`, `shared-allowed-issue-authors-csv`, `shared-token-policy`). Only `shared-proceed` gates jobs.

## Cutover and rollback

**Cutover:** the wrapper `uses` relative `./.github/workflows/gh-aw-mention-in-issue.lock.yml` (inherits the caller pin) instead of `elastic/ai-github-actions/.github/workflows/gh-aw-mention-in-issue.lock.yml@main`. Event routing, author gates, and onboard exclusions are unchanged.

Changes to note compared with the upstream lock:

- The lock imports `obs-defaults`, so `require-agent-success` is on and the `noop`, `missing-tool`, `missing-data`, and `report-incomplete` fallbacks do not open issues.
- The comment footer links to the oblt-aw README instead of `ela.st/github-ai-tools`.
- The lock drops the `allowed-bot-users`, `draft-prs`, `messages-footer`, and `report-failure-as-issue` inputs. The wrapper never set the first three, so their old defaults now live in the source.

**Rollback:** point the wrapper job back at the previous upstream lock and restore the old `with:` map:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-mention-in-issue.lock.yml@main
with:
  additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
  report-failure-as-issue: false
```

Keep `id-token: write` on the job; it is harmless for the upstream lock. Also remove `gh-aw-mention-in-issue.lock.yml` from `IN_REPO_SHARED_BASENAME_LOCKS_WITHOUT_REPORT_FAILURE_INPUT` in `scripts/validate_aw_workflow_report_failure_as_issue.py` so the validator requires `report-failure-as-issue: false` again for every caller (including upstream).

Copies in `elastic/ai-github-actions` remain for other consumers; this migration does not deprecate or remove them.

## References

- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `mention-in-issue`
- In-repo source: [`.github/workflows/gh-aw-mention-in-issue.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.md)
- In-repo lock: [`.github/workflows/gh-aw-mention-in-issue.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.lock.yml)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — `gh-aw-mention-in-issue`
