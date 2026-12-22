---
constants:
  model: &fleet-model gpt-5.3-codex
model: *fleet-model
safe-outputs:
  require-agent-success: true
  report-failure-as-issue: false
  report-failed-jobs: false
  noop:
    report-as-issue: false
  missing-tool:
    create-issue: false
  missing-data:
    create-issue: false
  report-incomplete:
    create-issue: false
tools:
  github:
    min-integrity: approved
    trusted-users: "github-actions[bot]"
---

## Observability defaults

Shared opinionated defaults for Observability-owned agentic workflows. Import this fragment from each in-repo `gh-aw-*.md` so model, failure reporting, and trusted users stay in one place.

Default model: `constants.model` (`&fleet-model`). Importing agents set `inputs.model.default: *fleet-model`.

Failure reporting: `report-failure-as-issue` and `report-failed-jobs` are off, and every default failure fallback that can open a tracking issue is set to `create-issue: false` / `report-as-issue: false` (`noop`, `missing-tool`, `missing-data`, `report-incomplete`). Keep those signals for run handling; do not open new issues.

Agent success gate: `require-agent-success` is on so safe-output writes are blocked when an agent job fails.

Note: `on.bots` cannot be declared in a shared fragment; pin bot actors on each workflow that needs them (for example `github-actions[bot]` and `buildkite-limited-access[bot]`).

Note: gh-aw merges imported `report-failed-jobs` into the main workflow `safe-outputs`; do not repeat it on importing workflows. Do not declare a bare `noop:` on the main workflow; that overrides this fragment and restores `report-as-issue: true`.

Note: on gh-aw >= v0.91.x, Copilot BYOK is the default and native `tools.web-fetch` needs `engine.copilot-sdk: true` on each importing workflow that declares `web-fetch`.
