# Agentic workflow source: `gh-aw-issue-fixer-unrestricted.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-issue-fixer-unrestricted.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.md) |
| Generated lock | [`.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml) |
| Invocation | `workflow_call` on `issues` events |
| Caller | [`obs-aw-security-fixer.yml`](obs-aw-security-fixer.md) |

## Purpose

Investigates an issue, posts a triage comment, and opens a draft PR for verified fixes. Unlike the restricted issue fixer, it may change files under `.github/`, including workflow YAML. The security fixer route uses it for SEC remediations that touch workflows.

Ported from `elastic/ai-github-actions` ([#2038](https://github.com/elastic/ai-github-actions/pull/2038)). The upstream copy stays for other consumers.

## Invocation and behavior

Inputs (all optional):

- `additional-instructions` — appended to the agent prompt
- `allowed-bot-users` — comma-separated bot logins for `on.bots` and the GitHub MCP `trusted-users` list (default `github-actions[bot]`)
- `github-token-policy` — Elastic TokenPolicy id; when set, the activation, agent, and safe-outputs jobs mint an OIDC ephemeral token through `WORKFLOW_TOKEN_POLICY`
- `model` — agent model (default `gpt-5.3-codex`)
- `setup-commands` — shell commands run before the agent starts

Optional secrets are `EXTRA_COMMIT_GITHUB_TOKEN` and `GH_AW_GITHUB_TOKEN`. The workflow is restricted to admins, maintainers, writers, and the allowed bots. It serializes work per issue number.

The agent can read and edit repository files and run commands, but cannot push directly. Its safe outputs can add one issue comment and create one draft PR. The PR safe output excludes `.github/` from the top-level dot-folder protection; other protected files (for example `CODEOWNERS`, dependency manifests and lock files, `README.md`) still follow the compiler's request-review policy.

## Access and outputs

The workflow declares `copilot-requests: write`, `id-token: write`, and read-only actions, contents, issues, and pull-request permissions. Writes go through safe outputs only. Failure meta-issues are off through [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md).

## Operational notes

Edit the `.md` source, then regenerate and verify the lock with `make compile-aw-check`. Do not hand-edit the lock. The compiled behavior also depends on the imported files under `gh-aw-fragments/`, in particular `workflow-edit-allowed.md`, `safe-output-create-pr.md`, and `ephemeral-github-token.md`.

Cutover and rollback steps for the security route are in [obs-aw-security-fixer.md](obs-aw-security-fixer.md#cutover-and-rollback).

## Sources

- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-fixer-unrestricted.lock.yml)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
