---
navigation_title: User guide
description: What Elastic developers do with oblt-aw — onboard and enable platform workflows, get Dependency Review or PR risk classification, configure those workflows, Automerge dependency or condition-based PRs, follow user journeys, define local AI assets, choose Automerge collections, and run your own scheduled automations (BYO).
applies_to: {}
---

# User guide

Procedures for developers and target repository owners who use OBLT Agentic Workflows in a target repository. Prefer [Get started](../get-started.md) if you are new.

:::{image} ../images/control-plane-dashboard-issue.png
:alt: Control Plane dashboard issue in a target repository
:screenshot:
:::

## I want to…

### Use platform workflows

Guides follow the usual path: onboard and enable, then PR risk journeys, then Automerge, then shared configuration.

| Goal | Guide |
|------|--------|
| Onboard a repository that is not registered yet | [Onboard a repository](onboard-a-repository.md) |
| Enable or disable an agentic workflow from the Control Plane dashboard | [Enable or disable an agentic workflow](enable-a-new-workflow.md) |
| Get Dependency Review on bot dependency pull requests | [Get Dependency Review on pull requests](dependency-review.md) |
| Configure the Dependency Review agentic workflow | [Configure Dependency Review](configure-dependency-review.md) |
| Get a risk classification for any PR | [Get a risk classification for any PR](pr-risk-classifier.md) |
| Configure the PR risk classification agentic workflow | [Configure PR risk classification](configure-pr-risk-classifier.md) |
| Automerge dependency PRs | [Automerge dependency PRs](automerge-dependency-prs.md) |
| Automerge any PR based on conditions | [Automerge any PR based on conditions](automerge-any-pr.md) |
| Configure the Automerge agentic workflow | [Configure Automerge](configure-automerge.md) |
| Opt in or opt out of Automerge dependency collections from the Control Plane dashboard | [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md) |
| See which Automerge dependency collections exist | [Choose Automerge dependency collections](automerge-services.md) |
| Define local AI assets for shipped agentic workflows | [Define local AI assets](local-ai-assets.md) |
| See what agentic workflows do and when they run | [Agentic workflow catalog by outcome](../knowledge-base/agentic-workflows/by-outcome.md) |

### User journeys

Step-by-step walkthroughs. Add new journey rows under the matching group as they land. Platform how-tos stay in [Use platform workflows](#use-platform-workflows).

#### Automerge — dependency PRs

| Journey | Guide |
|---------|--------|
| Enable dependency Automerge | [Journey 1](automerge-dependency-prs.md#journey-1-enable-dependency-automerge) |
| Optional: Dependency Review for merge-ready | [Journey 2](automerge-dependency-prs.md#journey-2-optional-dependency-review-for-merge-ready) |
| Prove a dependency PR can Automerge | [Journey 3](automerge-dependency-prs.md#journey-3-prove-a-dependency-pr-can-automerge) |
| Fail-closed (intentional skip) | [Journey 4](automerge-dependency-prs.md#journey-4-fail-closed-intentional-skip) |

How-to overview: [Automerge dependency PRs](automerge-dependency-prs.md).

#### Automerge — any PR (all-files)

| Journey | Guide |
|---------|--------|
| Enable non-dependency Automerge | [Journey 1](automerge-user-journeys.md#journey-1-enable-non-dependency-automerge) |
| Customize trigger labels | [Journey 2](automerge-user-journeys.md#journey-2-customize-trigger-labels) |
| Customize authors | [Journey 3](automerge-user-journeys.md#journey-3-customize-authors) |
| Customize forks (trusted contributor forks) | [Journey 4](automerge-user-journeys.md#journey-4-customize-forks-trusted-contributor-forks) |
| Prove a PR can Automerge | [Journey 5](automerge-user-journeys.md#journey-5-prove-a-pr-can-automerge) |
| Fail-closed (intentional skip) | [Journey 6](automerge-user-journeys.md#journey-6-fail-closed-intentional-skip) |
| Use a merge commit for main→staging syncs | [Merge-method rules](automerge-user-journeys.md#use-a-merge-commit-for-mainstaging-syncs) |

How-to overview: [Automerge any PR based on conditions](automerge-any-pr.md). Full walkthrough page: [Automerge user journeys](automerge-user-journeys.md).

#### Repo Scheduled

| Journey | Guide |
|---------|--------|
| First weekly automation (happy path) | [First weekly automation](run-scheduled-automations.md#first-weekly-automation-happy-path) |
| Buildkite build-error triage (capability + secret) | [Buildkite build-error triage](run-scheduled-automations.md#buildkite-build-error-triage-capability--secret) |
| Nothing should run (fail-closed paths) | [Fail-closed paths](run-scheduled-automations.md#nothing-should-run-fail-closed-paths) |

How-to overview: [Run scheduled automations](run-scheduled-automations.md).

### Customize in your repository (BYO)

Use this when you want a cron-driven agent with your own instruction Markdown. Enable `obs:repo-scheduled` on the Control Plane dashboard. You do not own locks, schedule clients, or compilation — the framework does. Declare automations in root `apm.yml` under `x-oblt-aw`.

| Goal | Guide |
|------|--------|
| Run your own scheduled automations (`obs:repo-scheduled`) | [Run your own scheduled automations](run-scheduled-automations.md) |

## Related

- [Admin guide](../admin-guide/index.md) — shipping or changing framework agentic workflows, secrets
- [Troubleshooting](../troubleshooting/index.md) — failed runs and common problems
