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

Step-by-step walkthroughs on area pages (not on the short how-tos). Add new rows under the matching group as they land. Platform how-tos stay in [Use platform workflows](#use-platform-workflows).

#### Automerge

Area page: [Automerge user journeys](automerge-user-journeys.md).

| Walkthrough | Guide |
|-------------|--------|
| Enable dependency Automerge | [Enable dependency Automerge](automerge-user-journeys.md#enable-dependency-automerge) |
| Use Dependency Review for merge-ready | [Use Dependency Review for merge-ready](automerge-user-journeys.md#use-dependency-review-for-merge-ready) |
| Prove a dependency PR can Automerge | [Prove a dependency PR can Automerge](automerge-user-journeys.md#prove-a-dependency-pr-can-automerge) |
| Fail-closed dependency skips | [Fail-closed dependency skips](automerge-user-journeys.md#fail-closed-dependency-skips) |
| Enable non-dependency Automerge | [Enable non-dependency Automerge](automerge-user-journeys.md#enable-non-dependency-automerge) |
| Customize trigger labels | [Customize trigger labels](automerge-user-journeys.md#customize-trigger-labels) |
| Customize authors | [Customize authors](automerge-user-journeys.md#customize-authors) |
| Customize forks | [Customize forks](automerge-user-journeys.md#customize-forks) |
| Prove a PR can Automerge | [Prove a PR can Automerge](automerge-user-journeys.md#prove-a-pr-can-automerge) |
| Fail-closed intentional skips | [Fail-closed intentional skips](automerge-user-journeys.md#fail-closed-intentional-skips) |
| Use a merge commit for main→staging syncs | [Use a merge commit for main→staging syncs](automerge-user-journeys.md#use-a-merge-commit-for-mainstaging-syncs) |

How-tos: [Automerge dependency PRs](automerge-dependency-prs.md), [Automerge any PR based on conditions](automerge-any-pr.md).

#### Repo Scheduled

Area page: [Repo Scheduled user journeys](repo-scheduled-user-journeys.md).

| Walkthrough | Guide |
|-------------|--------|
| First weekly automation | [First weekly automation](repo-scheduled-user-journeys.md#first-weekly-automation) |
| Buildkite build-error triage | [Buildkite build-error triage](repo-scheduled-user-journeys.md#buildkite-build-error-triage) |
| Nothing should run (fail-closed) | [Nothing should run (fail-closed)](repo-scheduled-user-journeys.md#nothing-should-run-fail-closed) |
| Migrate off a consumer-owned scheduled AW | [Migrate off a consumer-owned scheduled AW](repo-scheduled-user-journeys.md#migrate-off-a-consumer-owned-scheduled-aw) |

How-to: [Run scheduled automations](run-scheduled-automations.md).

### Customize in your repository (BYO)

Use this when you want a cron-driven agent with your own instruction Markdown. Enable `obs:repo-scheduled` on the Control Plane dashboard. You do not own locks, schedule clients, or compilation — the framework does. Declare automations in root `apm.yml` under `x-oblt-aw`.

| Goal | Guide |
|------|--------|
| Run your own scheduled automations (`obs:repo-scheduled`) | [Run your own scheduled automations](run-scheduled-automations.md) |

## Related

- [Admin guide](../admin-guide/index.md) — shipping or changing framework agentic workflows, secrets
- [Troubleshooting](../troubleshooting/index.md) — failed runs and common problems
