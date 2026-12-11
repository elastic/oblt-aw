# Agentic workflow source: `gh-aw-issue-triage.md`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Agentic Workflows |
| Authored source | [`.github/workflows/gh-aw-issue-triage.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.md) |
| Generated lock | [`.github/workflows/gh-aw-issue-triage.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml) |
| Invocation | `workflow_call`; called by the generic, security, and Resource Not Accessible by Integration triage routes |

## Purpose

Investigates an issue and posts one triage comment with a recommendation, findings, verification output, an action plan, and related items. When the caller passes `classification-labels`, the agent may also apply labels from that list. The workflow does not push code.

Ported from `elastic/ai-github-actions` under [#2648](https://github.com/elastic/oblt-aw/issues/2648). The prompt body is unchanged from upstream.

## Execution flow

Optional `setup-commands` run before the agent starts. The agent reads repository docs, searches related issues and PRs, and investigates the codebase with three sub-agents (Pick Three, Keep One). It can run tests or commands in the workspace to confirm a report. It then posts the comment and, when labels apply, calls `add_labels`. Route-specific rules, such as the security and Resource Not Accessible by Integration no-output and resolution-plan rules, come from `additional-instructions`.

## Inputs, outputs, and access

`workflow_call` inputs, all optional:

| Input | Default | Purpose |
| --- | --- | --- |
| `additional-instructions` | `""` | Appended to the prompt; routes put label semantics and route rules here |
| `allowed-bot-users` | `github-actions[bot]` | Bot actors allowed to trigger the run; also used as GitHub MCP `trusted-users` |
| `classification-labels` | `""` | Comma-separated label allowlist; empty means no labels are applied |
| `github-token-policy` | `""` | Elastic TokenPolicy id; when set, activation, agent, and safe-output jobs mint an OIDC ephemeral token |
| `model` | `gpt-5.3-codex` | Agent model; routes forward `apm.yml` `inputs.model` |
| `setup-commands` | `""` | Shell commands run before the agent starts |

Optional secret: `GH_AW_GITHUB_TOKEN`.

Permissions are `copilot-requests: write`, `actions: read`, `contents: read`, `issues: read`, `pull-requests: read`, and `id-token: write`. Safe outputs are one issue or discussion comment and up to three labels. A pre-processing step drops any label that is not in `classification-labels`.

Shared defaults come from [`obs-defaults`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md). Failure issues are off, so the lock does not declare the upstream `report-failure-as-issue` input. The upstream `messages-footer` input is also gone; the Obs [`messages-footer`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/messages-footer.md) fragment sets the footer.

## Operational notes

Edit the `.md` source, then run `make compile-aw-check` to regenerate and verify the lock. Do not hand-edit the generated lock.

Rollback for each route is documented on the route pages: [generic](obs-aw-issue-triage.md#cutover-and-rollback), [security](obs-aw-security-triage.md#cutover-and-rollback), and [Resource Not Accessible by Integration](obs-aw-resource-not-accessible-by-integration-triage.md#cutover-and-rollback). The `elastic/docs-actions` triage lock used by [docs-aw-ai-menu](docs-aw-ai-menu.md) is a separate workflow and is not affected.

## Sources

- [Authored workflow source](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.md)
- [Generated lock](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-issue-triage.lock.yml)
- [Prior upstream source](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-issue-triage.md)
- [Shared workflow fragments](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments)
