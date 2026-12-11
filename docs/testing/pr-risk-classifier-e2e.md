# E2E harness: `obs:pr-risk-classifier`

Live end-to-end harness for the fail-closed path of the PR risk classifier. It follows the [dependency-review harness](dependency-review-e2e.md) but tests a different outcome: the workflow is enabled, no consumer risk-level Markdown exists, and the route must comment with the highest risk and apply no trigger label.

## What this harness covers

Live E2E only against `elastic/oblt-aw`:

1. Check that the Control Plane dashboard enables `obs:pr-risk-classifier`, and that `apm.yml` on the default branch does not configure `pr-risk-classifier`. The harness never seeds risk-level Markdown.
2. Open an ephemeral same-repo draft PR with one fixture file. The branch uses the prefix `e2e/pr-risk-classifier/` and the PR has the label `e2e:pr-risk-classifier`. The PR is authored as `elastic-vault-github-plugin-prod[bot]` through the Vault `create-token` action.
3. Poll the caller workflow `trigger-obs-aw-pull-request.yml` for the leaf jobs `… / pr-risk-classifier / highest-risk-comment` and `… / pr-risk-classifier / reconcile-labels`. Both must succeed. The model leaf `… / pr-risk-classifier / pr-risk-classifier / conclusion` must be skipped.
4. Find a Vault/Actions bot comment that holds the highest-default marker and a
   complete bounded verdict (`---pr-risk-classifier:verdict---` …
   `---/pr-risk-classifier:verdict---`) with `risk: high` and
   `label_eligible: false`.
5. Read the final PR labels. `oblt-aw/ai/merge-ready` must not be present.
6. Close the PR and delete the branch. The harness records that the PR state is `CLOSED` and the branch is gone. A cleanup error fails the run.

The event orchestrator skips Automerge for this label and branch prefix, so a stray trigger label cannot arm a merge.

## Live case

| Case id | Expectation |
|---------|-------------|
| `empty-risk-defs-live` | High-risk comment from the `highest-risk-comment` leaf, model job skipped, no trigger label, fixture cleaned up |

## Fail-closed checks

- Every flag under `trigger` in `case.json` must be a real boolean and must be `true`. The harness rejects a missing, mistyped, or `false` flag before any remote call.
- The oracle reads `case.json` from the repository, not the harness copy in `outcome.json`.
- `pr_head_branch` must equal `fixture.branch` and start with the canonical prefix.
- The oracle checks the leaf job names, the comment markers, the parsed verdict, the author login, and the cleanup evidence, not only the boolean flags.

## How to run

```bash
gh workflow run e2e-pr-risk-classifier.yml
```

`e2e-all.yml` also calls this workflow. Unit coverage that needs no live run:

```bash
pytest tests/e2e/test_pr_risk_classifier_e2e.py -v
```

## Artifacts

Each run uploads `e2e-pr-risk-classifier-empty-risk-defs-live-<run_id>` with `outcome.json`, `oracle-report.json`, and `summary.json`.

## Related

- Config: [`config/obs/e2e-pr-risk-classifier.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/e2e-pr-risk-classifier.json)
- Harness and oracle: [`scripts/obs/e2e/`](https://github.com/elastic/oblt-aw/tree/main/scripts/obs/e2e)
- Route: [obs-aw-pr-risk-classifier](../workflows/obs-aw-pr-risk-classifier.md)
