# Workflow: `load-allowed-authors.yml`

## Overview

Source file: [.github/workflows/load-allowed-authors.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/load-allowed-authors.yml)

This reusable workflow reads [config/obs/allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) and [config/obs/allowed_issue_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_issue_authors.json) from `elastic/oblt-aw` and exposes both allow lists as workflow outputs.

Ingress uses the **PR** outputs to gate some PR-only workflows by author login (for example dependency-review `contains(fromJSON(...), user.login)`). `obs:pr-risk-classifier` passes the list into the wrapper as `shared-allowed-pr-authors-json` and appends consumer `policy.authors.allow-list` in `decide`. In-repo locks (`gh-aw-dependency-review`, `gh-aw-autoapprove`) sync `on.bots` / related lists from [config/obs/allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) via `make sync-allowed-pr-authors`; wrappers do not pass `allowed-bot-users`. Ingress uses **`allowed_issue_authors_csv`** for specialized GH-AW issue wrappers (security and resource-not-accessible triage/fixer), not for generic `obs-aw-issue-triage` / `obs-aw-issue-fixer`.

## Usage

Triggers:

- `workflow_call`

Called by ingress:

- [.github/workflows/aw-prelude.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-prelude.yml), job `load-oblt-aw-bot-allow-lists` (when `load-allowed-authors: true`)

Prelude runs this job only when `load-allowed-authors` is true and `github.event_name` is `pull_request` or `issues`.

The reusable workflow job id is `load-oblt-aw-bot-allow-lists` (workflow filename remains `load-allowed-authors.yml`).

## API / Interface

`workflow_call` outputs:

| Output | Type | Meaning |
|--------|------|---------|
| `allowed_pr_authors_json` | JSON array string | Compact JSON array of allowed PR author logins, used by ingress `contains(fromJSON(...), github.event.pull_request.user.login)` checks |
| `allowed_pr_authors_csv` | string | Same PR logins comma-separated for routes that still accept CSV allow-list inputs (compatibility until remaining upstream locks migrate) |
| `allowed_issue_authors_json` | JSON array string | Compact JSON array of allowed logins for issue-scoped `allowed-bot-users` (optional use by callers) |
| `allowed_issue_authors_csv` | string | Issue allow list comma-separated for `allowed-bot-users` on issue triage/fixer paths |

## Configuration

Top-level permissions:

- `contents: read`

The job checks out **`elastic/oblt-aw`** at `main` with sparse checkout (`fetch-depth: 1`) and reads:

- `config/obs/allowed_pr_authors.json`
- `config/obs/allowed_issue_authors.json`

It then emits outputs with:

- `jq -c .` for each `*_json` output
- `jq -r 'join(",")'` for each `*_csv` output

## References

- [docs/workflows/aw-prelude.md](aw-prelude.md)
- [config/obs/allowed_pr_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json)
- [config/obs/allowed_issue_authors.json](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_issue_authors.json)
