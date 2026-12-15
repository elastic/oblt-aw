# Workflow: `e2e-pr-risk-classifier.yml`

## At a glance

| | |
| --- | --- |
| Platform | GitHub Actions |
| Source | [`.github/workflows/e2e-pr-risk-classifier.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-pr-risk-classifier.yml) |
| Trigger | `workflow_dispatch` or `workflow_call` |

## Purpose

Runs live `obs:pr-risk-classifier` E2E cases against `elastic/oblt-aw`:

- **empty-risk-defs-live** — enabled workflow with no risk-level Markdown on the PR base; high-risk comment; no Automerge trigger label.
- **low-risk-automerge-live** — stacked base seeded from testdata `apm.yml`; model low verdict; merge-ready; Automerge into the temporary base.

It is not part of the default PR CI gate.

## Execution flow

The matrixed `e2e` job validates a manual `checkout-ref`, resolves a Vault token policy from `config/e2e.json` or `config/release.json`, creates an ephemeral GitHub token, installs Python dependencies, runs `pr_risk_classifier_e2e_harness.py`, and evaluates the outcome with `oracle_pr_risk_classifier_e2e.py` and `testdata/agentic/pr-risk-classifier`. It prints a failure summary and uploads artifacts with 30-day retention.

Each case runs under concurrency group `e2e-pr-risk-classifier-<case_id>` without cancelling an active run.

## Inputs, outputs, and access

Optional `checkout-ref` defaults to `main`. The job requests content and pull-request writes, Actions and check reads, issue writes, and OIDC. No repository secret is declared; the job uses the ephemeral token created from the configured workflow token policy.

## Sources

- [E2E workflow](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-pr-risk-classifier.yml)
- [Harness](https://github.com/elastic/oblt-aw/blob/main/scripts/obs/e2e/pr_risk_classifier_e2e_harness.py)
- [Oracle](https://github.com/elastic/oblt-aw/blob/main/scripts/obs/e2e/oracle_pr_risk_classifier_e2e.py)
- [PR risk classifier route](obs-aw-pr-risk-classifier.md)
- [Test fixtures](https://github.com/elastic/oblt-aw/tree/main/testdata/agentic/pr-risk-classifier)
