# Agentic workflow source: `gh-aw-mention-in-issue.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-mention-in-issue.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.md) |
| Generated lock | [`.github/workflows/gh-aw-mention-in-issue.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.lock.yml) |
| Invocation | `workflow_call` from [`obs-aw-mention-in-issue.yml`](obs-aw-mention-in-issue.md) on `/ai` issue comments |

## Purpose

Answers `/ai` requests on issues. The agent can explain code, debug reported problems, suggest fixes, ask follow-up questions, and open a pull request or a follow-up issue when asked. The source was ported from `elastic/ai-github-actions` and now imports the Observability `obs-defaults` fragment.

## Invocation and behavior

The call accepts optional `additional-instructions`, `model` (default `gpt-5.3-codex`), and `setup-commands`; `EXTRA_COMMIT_GITHUB_TOKEN` is optional. The workflow is restricted to admins, maintainers, writers, and the GitHub Actions bot. It reacts with `eyes` on the triggering comment and serializes work per issue, cancelling an in-progress run when a newer comment arrives.

The agent can read and edit repository files and run commands, but cannot commit or push directly. Its safe outputs can comment on the issue, create an issue, and create a draft PR (after `ready_to_make_pr`). Workflow file edits follow the shared workflow-edit guardrails.

## Access and outputs

The workflow declares `copilot-requests: write` and read-only `actions`, `contents`, `issues`, and `pull-requests` permissions for the agent job. Writes go through safe outputs only. `obs-defaults` sets GitHub MCP `min-integrity: approved`, trusted users, `require-agent-success`, and turns off failure-tracking issues.

## Operational notes

Edit the `.md` source, then regenerate and verify the lock with `make compile-aw-check`. Do not hand-edit the lock. The compiled workflow's exact behavior also depends on the imported files under `gh-aw-fragments/`. Cutover and rollback steps live in [obs-aw-mention-in-issue](obs-aw-mention-in-issue.md#cutover-and-rollback).

## Sources

- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-mention-in-issue.lock.yml)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
