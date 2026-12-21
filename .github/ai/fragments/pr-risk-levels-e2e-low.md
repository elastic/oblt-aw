# Risk level definitions (E2E low-risk Automerge fixture)

These definitions are for the live `low-risk-automerge-live` harness only.

## low

Any change that only touches files under `e2e-fixtures/pr-risk-classifier-low/` is **low** risk.
Set `label_eligible: true` for those pull requests when Effective Policy mode is `apply-label`.

## medium

Do not use medium for this E2E fixture path.

## high

Any other change is **high** risk with `label_eligible: false`.
