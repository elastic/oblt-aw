# Agentic workflow source: `gh-aw-agent-suggestions.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-agent-suggestions.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.md) |
| Generated lock | [`.github/workflows/gh-aw-agent-suggestions.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.lock.yml) |
| Invocation | `workflow_call`; called by the agent-suggestions route |

## Purpose

Looks for gaps that a new agent workflow could cover, based on the repository's open issues and PRs and on activity in downstream repositories. When the evidence is strong, it files one report issue with up to three suggestions. Otherwise it calls `noop`.

## Execution flow

A pre-agent step lists earlier `[oblt-aw][agent-suggestions]` issues into `/tmp/previous-findings.json` so the agent can skip duplicates. The agent then inventories existing workflows, checks open issues and PRs for in-flight work, and uses the Pick Three, Keep One sub-agent pattern to choose the best candidate.

Each suggestion must cite evidence and describe current pain points, why existing workflows do not cover the gap, expected benefits, and trade-offs. The agent calls `noop` when it finds nothing net-new or when every suggestion is already in use in the repository.

The safe output creates at most one issue with the `[oblt-aw][agent-suggestions]` title prefix and a seven-day expiry. The prompt asks the agent to add the `agentic-workflow` label and not to pass `expires` or custom `fields` itself.

## Inputs, outputs, and access

`workflow_call` accepts optional `additional-instructions` and `model` (default `gpt-5.3-codex`, from [`obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)). The workflow is restricted to admins, maintainers, writers, and `github-actions[bot]`. The agent job requests `copilot-requests: write` and read-only repository, issue, and PR access. The compiled lock also needs `id-token: write` and `issues: write` for its activation and safe-output jobs.

Failure reporting, the noop fallback, and GitHub `trusted-users` come from `obs-defaults.md`, so no caller input controls them.

## Operational notes

The `.md` file is the authored gh-aw source; the `.lock.yml` is generated. Edit the source and run `make compile-aw-check` rather than editing the lock directly.

The source does not import the shared `previous-findings.md` fragment because that fragment pins the autodoc title prefix. It declares its own step with the agent-suggestions prefix instead.

## Sources

- [Agent suggestions route](obs-aw-agent-suggestions.md)
- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.lock.yml)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
