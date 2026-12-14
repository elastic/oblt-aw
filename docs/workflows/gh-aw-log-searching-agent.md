# Agentic workflow source: `gh-aw-log-searching-agent.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-log-searching-agent.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-log-searching-agent.md) |
| Generated lock | [`.github/workflows/gh-aw-log-searching-agent.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-log-searching-agent.lock.yml) |
| Invocation | `workflow_call`; called by the Resource Not Accessible detector `search` matrix job |

## Purpose

Searches recent GitHub Actions logs of one workflow for exact terms, then has the agent investigate the matches. The prompt prefers `noop` when there are no matches or nothing actionable; qualifying findings create a single issue.

## Execution flow

1. A preflight step lists runs of the target workflow within the lookback window, filters them by conclusion, downloads their logs, and greps each log for every search term. It writes a manifest and per-run match files under `/tmp/gh-aw/search-results/`.
2. A second step lists issues whose title contains `title-prefix` (any state, up to 100) into `/tmp/gh-aw/previous-findings.json`. The step fails if the lookup fails, so the agent never runs without duplicate detection.
3. The agent reads the manifest and match files, skips findings already covered by previous issues, and either calls `noop` or creates one issue. The safe output allows at most one issue with a seven-day expiry.

## Inputs, outputs, and access

| Input | Required | Default | Notes |
| --- | --- | --- | --- |
| `additional-instructions` | no | `""` | Appended to the prompt |
| `conclusion` | no | `failure` | `failure`, `success`, `cancelled`, or `any` |
| `days` | no | `7` | Lookback window in days |
| `max-runs` | no | `20` | Maximum runs to download logs from |
| `model` | no | `gpt-5.3-codex` | Matches the `obs-defaults` framework default |
| `search-terms` | yes | | Comma-separated exact-match terms |
| `title-prefix` | no | `[log-search]` | Issue title prefix and previous-findings scope |
| `workflow` | yes | | Workflow file name or numeric ID to search |

The workflow is restricted to admins, maintainers, writers, and `github-actions[bot]`. It requests `copilot-requests: write` and read-only Actions, contents, and issues access. The lock declares only the optional `GH_AW_*` secrets that gh-aw generates; Copilot runs with `github.token`.

Model, failure reporting, and trusted users come from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md). Failed runs do not open `[aw]` tracking issues, and `noop` does not report as an issue.

## Differences from the upstream source

The source started from `elastic/ai-github-actions` and merged Observability defaults:

- Imports `obs-defaults.md` and drops the bare `noop:` safe output and the Copilot CLI version pin.
- Pins `on.bots` to `github-actions[bot]`; the `allowed-bot-users` input is gone.
- Removes the `messages-footer` and `setup-commands` inputs. The local `messages-footer` fragment sets the footer, and no caller passes setup commands.
- Inlines the previous-findings lookup with `title-prefix` instead of importing the local `previous-findings.md` fragment, which is fixed to the autodoc prefix.

The search step, prompt, concurrency group, and the inputs the detector passes are unchanged.

## Cutover and rollback

Cutover: the detector `search` job uses `./.github/workflows/gh-aw-log-searching-agent.lock.yml` (under [#2649](https://github.com/elastic/oblt-aw/issues/2649) / [#1876](https://github.com/elastic/oblt-aw/issues/1876)). See [Resource Not Accessible detector](obs-aw-resource-not-accessible-by-integration-detector.md#cutover-and-rollback) for the rollback snippet.

The upstream `gh-aw-log-searching-agent` in `elastic/ai-github-actions` stays in place for other consumers.

## Operational notes

The `.md` file is the authored gh-aw source; the `.lock.yml` is generated. Edit the source and run `make compile-aw-check` rather than editing the lock directly.

The concurrency group is `${{ github.workflow }}-log-searching-agent` with `cancel-in-progress: true`. In a reusable workflow, `github.workflow` is the caller's name, so parallel matrix legs share one group and cancel each other. This matches the upstream behavior and is not changed by the cutover.

## Sources

- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-log-searching-agent.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-log-searching-agent.lock.yml)
- [Resource Not Accessible detector](obs-aw-resource-not-accessible-by-integration-detector.md)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-log-searching-agent.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-log-searching-agent.lock.yml)
