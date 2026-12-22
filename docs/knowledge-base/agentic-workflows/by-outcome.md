---
navigation_title: Catalog by outcome
description: OBLT Agentic Workflows grouped by organization, then by developer outcome — what each does, maturity, and how to enable.
applies_to: {}
---

# Agentic workflow catalog by outcome

Consumer agentic workflows registered for Observability (`config/obs/workflow-registry.json`), Docs (`config/docs/workflow-registry.json`), and Security (`config/security/workflow-registry.json`; includes shared services via `include_common` with active `pull_request` and `status` routes). Grouped by organization, then by outcome. Each row links to enablement and the framework doc. For upstream agentic workflow encyclopedias, use [AI GitHub Actions](https://elastic.github.io/ai-github-actions/).

How to turn a row on or off: [Enable or disable an agentic workflow](../../user-guide/enable-a-new-workflow.md). Maturity meanings: [Workflow maturity](../../operations/workflow-maturity.md).

```mermaid
flowchart TB
  subgraph obs [Observability]
    subgraph obs_issues [Issues]
      IT[Issue Triage]
      MI[Mention in Issue]
      DID[Duplicate Issue Detector]
      IF[Issue Fixer]
      AS[Agent Suggestions]
    end
    subgraph obs_prs [Pull requests]
      AD[Automated Documentation]
      DR[Dependency Review]
      PAD[PR Actions Detective]
      PBD[PR Buildkite Detective]
      PRC[PR Risk Classifier]
      RNA[Resource Not Accessible]
    end
    subgraph obs_security [Security]
      SEC[Security detector]
    end
    subgraph obs_deps [Dependency updates]
      AM[Automerge]
    end
  end
  subgraph docs [Docs]
    subgraph docs_issues [Issues]
      DIM[Docs Issue AI Menu]
    end
    subgraph docs_prs [Pull requests]
      DPM[Docs PR AI Menu]
    end
  end
```

:::{image} ../../images/control-plane-dashboard-issue.png
:alt: Control Plane dashboard catalog table showing workflows, maturity, and descriptions
:screenshot:
:::

## Observability

### Issues

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Issue Triage | early-adoption | Triages newly opened issues | [obs-aw-issue-triage](../../workflows/obs-aw-issue-triage.md) |
| Mention in Issue | early-adoption | `/ai` assistant on issues (questions, debug, PRs) | [obs-aw-mention-in-issue](../../workflows/obs-aw-mention-in-issue.md) |
| Duplicate Issue Detector | experimental | Flags likely duplicate issues | [obs-aw-duplicate-issue-detector](../../workflows/obs-aw-duplicate-issue-detector.md) |
| Issue Fixer | experimental | Generic `/ai implement` fixes (non-security paths) | [obs-aw-issue-fixer](../../workflows/obs-aw-issue-fixer.md) |
| Agent Suggestions | experimental | Suggests agentic workflows for the repository | [obs-aw-agent-suggestions](../../workflows/obs-aw-agent-suggestions.md) |

### Pull requests

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Automated Documentation | stable | Finds doc gaps and opens issues/PRs | [obs-aw-autodoc](../../workflows/obs-aw-autodoc.md) |
| Dependency Review | stable | Labels bot dependency PRs when merge-ready | [Get Dependency Review on pull requests](../../user-guide/dependency-review.md), [Configure Dependency Review](../../user-guide/configure-dependency-review.md), [obs-aw-dependency-review](../../workflows/obs-aw-dependency-review.md) |
| PR Actions Detective | early-adoption | Diagnoses failed GitHub Actions runs on a PR | [obs-aw-pr-actions-detective](../../workflows/obs-aw-pr-actions-detective.md) |
| PR Buildkite Detective | stable | Diagnoses Buildkite failures on a PR | [obs-aw-estc-pr-buildkite-detective](../../workflows/obs-aw-estc-pr-buildkite-detective.md) |
| PR Risk Classifier | experimental | Comments a structured risk verdict and may apply an Automerge trigger label | [Get a risk classification for any PR](../../user-guide/pr-risk-classifier.md), [Configure the PR risk classification agentic workflow](../../user-guide/configure-pr-risk-classifier.md), [obs-aw-pr-risk-classifier](../../workflows/obs-aw-pr-risk-classifier.md) |
| Resource Not Accessible by Integration | early-adoption | Detects, triages, and fixes that Actions error | [obs-aw-resource-not-accessible-by-integration-detector](../../workflows/obs-aw-resource-not-accessible-by-integration-detector.md) |

### Security

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Security | early-adoption | Static checks on workflows, scripts, and manifests; opens issues | [obs-aw-security-detector](../../workflows/obs-aw-security-detector.md) |

Related: [Security triage](../../workflows/obs-aw-security-triage.md), [Security fixer](../../workflows/obs-aw-security-fixer.md), [Security issue superseder](../../workflows/obs-aw-security-issue-superseder.md), [Security scanning ruleset](../../workflows/security-scanning-ruleset.md), [Security routing](../../routing/security-routing.md).

### Dependency updates / Automerge

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Automerge | stable | Arms and squash-merges allowed bot PRs when checks are green | [Configure Automerge](../../user-guide/configure-automerge.md), [Automerge dependency PRs](../../user-guide/automerge-dependency-prs.md), [Automerge any PR based on conditions](../../user-guide/automerge-any-pr.md), [Automerge user journeys](../../user-guide/automerge-user-journeys.md), [Choose Automerge dependency collections](../../user-guide/automerge-services.md), [obs-aw-automerge](../../workflows/obs-aw-automerge.md) |

## Docs

### Issues

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Docs Issue AI Menu | experimental | Issue AI menu for the Docs org | [docs-aw-ai-menu](../../workflows/docs-aw-ai-menu.md) |

### Pull requests

| Agentic workflow | Maturity | What it does | Docs |
|----------|----------|--------------|------|
| Docs PR AI Menu | experimental | PR AI menu for the Docs org | [docs-aw-pr-ai-menu](../../workflows/docs-aw-pr-ai-menu.md) |

Framework source docs (not in the sidebar): [workflow documentation index](../../workflows/index.md).
