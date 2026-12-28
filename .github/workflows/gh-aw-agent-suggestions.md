---
inlined-imports: true
name: "Agent Suggestions"
description: "Suggest new agent workflows based on repo needs and downstream activity"
imports:
  - gh-aw-fragments/elastic-tools.md
  - gh-aw-fragments/formatting.md
  - gh-aw-fragments/mcp-pagination.md
  - gh-aw-fragments/messages-footer.md
  - gh-aw-fragments/network-ecosystems.md
  - gh-aw-fragments/obs-defaults.md
  - gh-aw-fragments/pick-three-keep-one.md
  - gh-aw-fragments/rigor.md
  - gh-aw-fragments/runtime-bootstrap.md
  - gh-aw-fragments/runtime-install.md
  - gh-aw-fragments/safe-output-create-issue.md
  - gh-aw-fragments/scheduled-audit.md
engine:
  id: copilot
  # Required on gh-aw >= v0.91.x: BYOK Copilot disables native web-fetch unless SDK mode is on.
  copilot-sdk: true
  # Caller/APM override; default matches obs-defaults. Overrides imported top-level model.
  model: ${{ inputs.model }}
on:
  stale-check: false
  workflow_call:
    inputs:
      additional-instructions:
        description: "Repo-specific instructions appended to the agent prompt"
        type: string
        required: false
        default: ""
      model:
        description: >-
          Agent model id or alias. Defaults to the framework default from
          obs-defaults (gpt-5.3-codex). Set via apm.yml inputs.model to override.
        type: string
        required: false
        default: "gpt-5.3-codex"
  roles: [admin, maintainer, write]
  bots:
    - "github-actions[bot]"
concurrency:
  group: ${{ github.workflow }}-agent-suggestions
  cancel-in-progress: true
permissions:
  copilot-requests: write
  contents: read
  issues: read
  pull-requests: read
tools:
  github:
    toolsets: [repos, issues, pull_requests, search]
  bash: true
  web-fetch:
strict: false
safe-outputs:
  activation-comments: false
  create-issue:
    max: 1
    title-prefix: "[oblt-aw][agent-suggestions] "
    close-older-key: "[oblt-aw][agent-suggestions]"
    close-older-issues: false
    expires: 7d
timeout-minutes: 90
# The shared previous-findings fragment pins the autodoc title prefix, so this
# workflow lists its own prior reports.
steps:
  - name: List previous findings
    env:
      GH_TOKEN: ${{ github.token }}
      TITLE_PREFIX: "[oblt-aw][agent-suggestions]"
    run: |
      set -euo pipefail
      # Fail closed: an empty history would disable duplicate detection.
      gh issue list \
        --repo "$GITHUB_REPOSITORY" \
        --search "in:title \"$TITLE_PREFIX\"" \
        --state all \
        --limit 100 \
        --json number,title,state \
        > /tmp/previous-findings.json
---

Suggest new agent workflows that would materially improve software development for this repository and its downstream users.

## Previous Findings

Before filing a new issue, check `/tmp/previous-findings.json` for issues this agent has already filed.

- Run `cat /tmp/previous-findings.json` to read the list of previously filed issue numbers and titles.
- If your finding closely matches an open or recently-closed issue in that list, call `noop` instead of filing a duplicate.
- Only file a new issue when the finding is genuinely distinct from all previous findings.

## Report Assignment

### Data Gathering

1. **Inventory existing workflows**
   - Read `README.md` and `gh-agent-workflows/README.md` to list current workflows, triggers, and scopes.
   - Skim `gh-agent-workflows/` directory names to confirm what already exists.

2. **Check for duplicates or in-flight work**
   - Search open issues for existing requests: `repo:{owner}/{repo} is:issue is:open (agent OR workflow OR automation)`.
   - Search open PRs for new workflows: `repo:{owner}/{repo} is:pr is:open (agent OR workflow)`.
   - Search past reports: `repo:{owner}/{repo} is:issue in:title "[oblt-aw][agent-suggestions]"`.

3. Use the **Pick Three, Keep One** pattern for the data gathering phase: spawn 3 `general-purpose` sub-agents, each investigating from a different angle (e.g., different workflow categories, different improvement types such as new workflows vs. enhancements vs. integrations, different downstream repo segments). Include the existing workflow inventory, repo conventions, and the full "What to Suggest" criteria in each sub-agent prompt. Each sub-agent should return its best candidate suggestion with evidence or recommend `noop`.

4. **Evaluate software development needs in this repo**
   - Review open issues and PRs updated in the last 30 days for recurring work patterns (maintenance, docs, testing, releases, dependency updates).
   - Identify any recurring tasks that are not already covered by existing agents.

5. **Evaluate downstream activity**
   - Discover downstream repos using these workflows:
     `github-search_code: query="org:elastic elastic/ai-github-actions/.github/workflows/gh-aw- language:yaml"`.
   - For 3-5 active downstream repos, review open issues and PRs updated in the last 30 days.
   - Look for recurring needs that could be automated by a new agent workflow.

### What to Suggest

- Propose **1–3** new workflows only when there is strong evidence of a gap.
- Each suggestion must include:
  - **Proposed workflow name**
  - **Trigger** (schedule, issue/PR events, slash command)
  - **Purpose and scope**
  - **Proposed safe outputs** (issue, PR, comment)
  - **Evidence** (links to issues/PRs or downstream repo activity)
  - **Current pain points** backed by that evidence
  - **Why it is not already covered** by existing workflows
  - **Expected benefits** (engineering productivity, review quality, cycle time, risk reduction)
  - **Trade-offs and rollout considerations**

### Noop

Call `noop` when there are no net-new recommendations, or when every recommendation only suggests workflows or features already in use in this repository. Do not create an issue in that case.

If no strong, actionable gaps are found, call `noop` with:
"Agent suggestions skipped — no clear, actionable gaps found in current workflows or downstream needs".

### Issue Output Rules

- When calling `create_issue`, include `agentic-workflow` in `labels`.
- Do not pass `expires` or other custom issue `fields` in `create_issue` output. The safe-outputs handler applies the 7-day expiration.

### Issue Format

**Issue title:** Agent suggestions - YYYY-MM-DD

**Issue body:**

> ## Agent Suggestions
> **Date:** YYYY-MM-DD
>
> ### 1. [Proposed workflow name]
> **Trigger:** [event or schedule]
> **Purpose:** [what it does and why it helps]
> **Proposed safe outputs:** [create-issue/create-pull-request/add-comment]
> **Evidence:** [links]
> **Current pain points:** [what hurts today, tied to the evidence]
> **Why not covered already:** [short explanation]
> **Expected benefits:** [productivity, review quality, cycle time, risk reduction]
> **Trade-offs and rollout:** [costs, risks, and how to roll it out]
>
> ### 2. [Next suggestion if any]
>
> ## Duplicate Checks
> - [Links to open issues/PRs reviewed]
>
> ## Downstream Signals
> - [Repo + issue/PR links]
>
> ## Suggested Next Steps
> - [ ] [Actionable follow-up]

${{ inputs.additional-instructions }}
