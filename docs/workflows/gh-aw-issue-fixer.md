# Agentic workflow source: `gh-aw-issue-fixer.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-issue-fixer.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.md) |
| Generated lock | [`.github/workflows/gh-aw-issue-fixer.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml) |
| Invocation | Reusable workflow source; the compiled lock is called by the issue-fixer and resource-not-accessible-by-integration fixer routes |

## Purpose

Investigates an issue, posts a triage comment with findings and an action plan, and opens a draft pull request when the fix is small and verified. The restricted edit guardrails from `workflow-edit-guardrails.md` and the protected-files list from `safe-output-create-pr.md` apply to every PR it proposes.

Ported from `gh-aw-issue-fixer` in [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions). The prompt, permissions, imports, and `min-integrity: approved` match upstream. The upstream copy stays in place for other consumers.

## Differences from upstream

- Imports `obs-defaults.md`. Failure reporting is off in the lock (no meta-issues for failures or `noop`), and safe-output writes are blocked when the agent job fails.
- No `messages-footer`, `draft-prs`, or `report-failure-as-issue` inputs. The local `messages-footer.md` fragment uses the oblt-aw footer, `safe-output-create-pr.md` always opens draft PRs, and `obs-defaults.md` owns failure reporting.
- The `github-token-policy` input maps to `WORKFLOW_TOKEN_POLICY` for the local `ephemeral-github-token.md` fragment. The lock mints in `activation`, `agent`, and `safe_outputs`, but not in `conclusion`, which compiler v1.3.x does not allow.
- No Copilot CLI version pin. Upstream pins `1.0.98` for its gh-aw v0.92.5 compiler; this repository compiles with the version in `.aw-compiler-version`.

## Inputs, outputs, and access

`workflow_call` accepts optional `additional-instructions`, `allowed-bot-users` (default `github-actions[bot]`), `github-token-policy`, `model` (default `gpt-5.3-codex`), and `setup-commands`. Optional secrets are `EXTRA_COMMIT_GITHUB_TOKEN` and `GH_AW_GITHUB_TOKEN`. `allowed-bot-users` sets both `on.bots` and `tools.github.trusted-users`.

Outputs include `created_pr_number` and `created_pr_url`. Both wrappers use `created_pr_number` to request reviewers or to comment on the source issue when no PR was opened.

Permissions are `copilot-requests: write`, `actions: read`, `contents: read`, `issues: read`, `pull-requests: read`, and `id-token: write`. Safe outputs are one issue comment and one draft pull request (patch size up to 10,240 KB).

## Operational notes

Edit the `.md` source, then run `make compile-aw-check` to regenerate and verify the lock. Do not hand-edit the generated lock.

Route-specific instructions stay on the wrappers (`platform-additional-instructions`), so both routes share one lock contract. See [Issue Fixer](obs-aw-issue-fixer.md) and [Resource not accessible by integration fixer](obs-aw-resource-not-accessible-by-integration-fixer.md) for cutover and rollback.

## Sources

- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer.lock.yml)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
- [Upstream source in elastic/ai-github-actions](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-fixer.md)
