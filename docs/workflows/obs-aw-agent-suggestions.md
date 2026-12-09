# Workflow: `obs-aw-agent-suggestions.yml`

## Overview

Source file: [.github/workflows/obs-aw-agent-suggestions.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-agent-suggestions.yml)

This reusable wrapper runs the Observability-owned agent-suggestions workflow. The agent looks for gaps that a new agent workflow could cover and files one report issue when the evidence is strong.

## Prerequisites

- Triggered via `workflow_call`.

## Usage

Jobs:

- `resolve-apm-assets`: calls [`aw-resolve-agentic-assets.yml`](aw-resolve-agentic-assets.md) to merge consumer APM instructions and the optional `inputs.model` override. It passes no platform instructions.
- `agent-suggestions`: calls the in-repo lock.

The job `agent-suggestions` calls:

```yaml
uses: ./.github/workflows/gh-aw-agent-suggestions.lock.yml
```

Edit the GH-AW source [`.github/workflows/gh-aw-agent-suggestions.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.md) and compile with `make compile-aw-check` from the repository root. Do not hand-edit the lock. See [gh-aw-agent-suggestions](gh-aw-agent-suggestions.md) for the source details.

### Opinionated vs preserved

| Opinionated (Observability-owned) | Preserved as lock inputs |
|-----------------------------------|--------------------------|
| Model default, failure-issue suppression, and GitHub `trusted-users` via [`obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) | `additional-instructions` (consumer APM fragments from `aw-resolve-agentic-assets`) |
| Issue title prefix `[oblt-aw][agent-suggestions]` and previous-findings lookup in [`gh-aw-agent-suggestions.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-agent-suggestions.md) | `model` (APM `inputs.model` when set; otherwise `gpt-5.3-codex`) |
| Prompt rules that the wrapper used to pass as platform instructions (see below) | |
| Comment footer via [`messages-footer.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/messages-footer.md) | |
| Bot actor hardcoded on the source (`github-actions[bot]`) | |

The source prompt enforces these rules:

- Call `noop` and do not create an issue when there are no net-new recommendations, or when every recommendation is already in use in the repository.
- Add the `agentic-workflow` label to created report issues.
- Do not pass `expires` or custom issue `fields` from agent output. The safe-outputs handler applies the seven-day expiry (`expires: 7d`).
- Give each recommendation detailed analysis: pain points and evidence, why existing workflows do not cover the gap, expected benefits, and trade-offs.

## Configuration

Permissions on the `agent-suggestions` job:

- `actions: read`
- `contents: read`
- `copilot-requests: write`
- `id-token: write` (required by the gh-aw v1.3.x lock)
- `issues: write`
- `pull-requests: read`

## API / Interface

`workflow_call` inputs come from the event orchestrator: `shared-proceed` gates the route, and the other `shared-*` inputs are part of the common route contract. The wrapper does not forward them to the lock.

## Cutover and rollback

**Cutover:** the `agent-suggestions` job uses the relative `./.github/workflows/gh-aw-agent-suggestions.lock.yml`, so it inherits the caller's pin (client `@v0` or the framework tip). It passes only `additional-instructions` and `model`.

**Rollback:** point the job back at the previous upstream lock and restore the platform instructions on `resolve-apm-assets`:

```yaml
  resolve-apm-assets:
    # ...
    with:
      workflow-basename: obs-aw-agent-suggestions.yml
      platform-additional-instructions: |
        Additional requirements for this repository:

        - If there are no net-new recommendations, or if recommendations only suggest workflows/features already in use in this repository, call `noop` and do not create any issue.
        - If a report issue is created, include `agentic-workflow` in issue labels.
        - Do not pass `expires` or other custom issue `fields` in `create_issue` output; expiration is applied automatically by the workflow safe-outputs handler.
        - Add detailed analysis for every recommendation, including:
          - Current pain points and supporting evidence
          - Why existing workflows do not fully cover the gap
          - Expected benefits of implementation (engineering productivity, review quality, cycle time, risk reduction)
          - Potential trade-offs and rollout considerations

        When calling `create_issue`, ensure the output includes:
        - `labels`: contains `agentic-workflow`

  agent-suggestions:
    # ...
    uses: elastic/ai-github-actions/.github/workflows/gh-aw-agent-suggestions.lock.yml@main
    with:
      title-prefix: "[oblt-aw][agent-suggestions]"
      additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
      report-failure-as-issue: false
```

Keep `report-failure-as-issue: false` in the rollback `with:` block. `scripts/validate_aw_workflow_report_failure_as_issue.py` exempts `gh-aw-agent-suggestions.lock.yml` by basename, so it does not flag the upstream call if that input is missing.

The copy in `elastic/ai-github-actions` stays in place for other consumers. This cutover does not deprecate or remove it.

## References

- In-repo source: [gh-aw-agent-suggestions](gh-aw-agent-suggestions.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — `gh-aw-agent-suggestions`
- Routing rules: [docs/routing/agent-suggestions-routing.md](../routing/agent-suggestions-routing.md)
- Shared model defaults: [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)
