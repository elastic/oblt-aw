# Workflow: `obs-aw-event-pull-request.yml`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Actions reusable workflow |
| Source | [`.github/workflows/obs-aw-event-pull-request.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-event-pull-request.yml) |
| Trigger | `workflow_call`, invoked by the Observability pull-request client template |

## Purpose

Routes pull-request events through one shared prelude to automerge, dependency review, and PR risk classifier, while excluding dedicated same-repository E2E fixture pull requests where appropriate.

## Execution flow

`run-aw-prelude` evaluates route gates and loads the allowed PR-author lists. The `automerge` job runs for `opened`, `synchronize`, `reopened`, or `labeled` when prelude allows the route; author, fork, and trigger-label gates run inside `obs-aw-automerge` verify against consumer `apm.yml`. It excludes the ESTC, PR Actions Detective, dependency-review, and pr-risk-classifier E2E fixture branches. The `dependency-review` job runs for eligible `opened`, `synchronize`, `reopened`, or `ready_for_review` events and excludes the ESTC, PR Actions Detective, and pr-risk-classifier fixtures; the dependency-review fixture is intentionally not excluded from this route. The `pr-risk-classifier` job runs for the same eligible actions (without `ready_for_review`) and excludes ESTC, PR Actions Detective, and dependency-review fixtures; author and fork gates run inside the wrapper `decide` job (control-plane bots plus consumer `policy.authors` / `policy.forks`). It also skips when Dependency Review is enabled and the PR author is on the control-plane allow list, so Dependency Review owns the risk story on those PRs. Same-repo `e2e:pr-risk-classifier` and `e2e:pr-risk-classifier-low` fixtures are exempt so classifier E2E can still run when Dependency Review is enabled on the dashboard.

Each route also requires its `proceed-by-workflow` gate and calls the corresponding reusable workflow with shared token policy (and author lists where needed).

## Inputs, outputs, and access

No inputs, outputs, or secrets are declared. Top-level permissions are `contents: read`; called jobs receive route-specific write permissions and OIDC access.

## Sources

- [Event orchestrator](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-event-pull-request.yml)
- [Automerge](obs-aw-automerge.md)
- [Dependency review](obs-aw-dependency-review.md)
- [PR Risk Classifier](obs-aw-pr-risk-classifier.md)
- [Observability client templates](obs-aw-client-template.md)
- [Shared prelude](aw-prelude.md)
