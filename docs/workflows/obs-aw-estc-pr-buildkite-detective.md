# Workflow: `obs-aw-estc-pr-buildkite-detective.yml`

## Overview

Source file: [.github/workflows/obs-aw-estc-pr-buildkite-detective.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-estc-pr-buildkite-detective.yml)

Reusable wrapper that calls the Observability-owned PR Buildkite Detective lock in this repository. Client `trigger-obs-aw-status.yml` routes failed Buildkite `status` events here when prelude allows `obs:estc-pr-buildkite-detective`.

Landing home for this primitive (pilot under [#1882](https://github.com/elastic/oblt-aw/issues/1882) / [#1876](https://github.com/elastic/oblt-aw/issues/1876)): **`elastic/oblt-aw`**.

## Prerequisites

- Triggered via `workflow_call` from the status event orchestrator (`obs-aw-event-status.yml` ← client `trigger-obs-aw-status.yml`).
- Required secret: `BUILDKITE_API_TOKEN` — a Buildkite API token with read access to build logs for the repository's Buildkite organization. In consumer repositories, provision **`BUILDKITE_LOGS_API_TOKEN`** (mapped by `trigger-obs-aw-status.yml`).
- Control Plane activation: `activation_requirements.required_secrets` for this service lists `BUILDKITE_LOGS_API_TOKEN` (repository secret). Checking the dashboard checkbox without that repo secret unchecks the workflow and comments on the Control Plane dashboard issue. See [aw-dashboard-audit](aw-dashboard-audit.md).

## Usage

Ingress routes here when:

- `github.event_name == 'status'`,
- `github.event.state == 'failure'`, and
- `github.event.context` contains `buildkite`, and
- Control Plane dashboard gate passes for registry id `estc-pr-buildkite-detective` (`enabled-workflows` contains `obs:estc-pr-buildkite-detective`).

The job `estc-pr-buildkite-detective` calls:

```yaml
uses: ./.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml
```

Edit the GH-AW source [`.github/workflows/gh-aw-estc-pr-buildkite-detective.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-estc-pr-buildkite-detective.md) and compile with `make compile-aw-check` from the repository root (do not hand-edit the lock).

### Opinionated vs preserved

| Opinionated (Observability-owned) | Preserved as lock inputs |
|-----------------------------------|--------------------------|
| Model, failure-issue suppression (`report-failure-as-issue` / `report-failed-jobs` false; `noop` / `missing-tool` / `missing-data` / `report-incomplete` do not create issues), and GitHub `trusted-users` via [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md) | `additional-instructions` (from `aw-resolve-agentic-assets`) |
| Comment footer via [`.github/workflows/gh-aw-fragments/messages-footer.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/messages-footer.md) (What is this? → [oblt-aw README](https://github.com/elastic/oblt-aw/blob/main/README.md)) | `buildkite-log-tail-lines` (from consumer `apm.yml` `inputs`, default `150`, max `2000`) |
| Bot actors hardcoded on the source (`github-actions[bot]`, `buildkite-limited-access[bot]`) — GH-AW does not allow `on.bots` in shared fragments | `setup-commands` (joined from consumer `apm.yml` when non-empty) |
| Wrapper exposes `shared-proceed`, `shared-org-key`, and the Buildkite secret | |

Shared compile imports for this workflow also include the other files under [`.github/workflows/gh-aw-fragments/`](https://github.com/elastic/oblt-aw/tree/main/.github/workflows/gh-aw-fragments).

## Configuration

Permissions on the agent job:

- `actions: read`
- `contents: read`
- `issues: read`
- `pull-requests: read`
- `copilot-requests: write`

The wrapper call requests `id-token: write` when invoking the gh-aw v1.3.x lock.

Conclusion and safe-outputs jobs request `pull-requests: write` only (no `issues: write`); failure fallbacks do not create tracking issues.

## API / Interface

Wrapper `workflow_call` contract:

- Input: `shared-proceed` (`required: true`)
- Input: `shared-org-key` (`required: true`) — consuming org for APM / dashboard identity
- Secret: `BUILDKITE_API_TOKEN` (`required: true`)

Lock inputs passed by the wrapper:

- `additional-instructions` — resolved framework + consumer instructions
- `buildkite-log-tail-lines` — trailing Buildkite log lines per failed job. Wrapper defaults only when the resolved value is JSON `null` or `""` via `toJSON(…) == 'null' || toJSON(…) == '""'` (GHA loose `== null` treats `0` as null). An explicit `0` reaches prefetch and fails closed. Set under `x-oblt-aw.<org-key>.workflows.estc-pr-buildkite-detective.inputs` in consumer `apm.yml`. Allowed range is 1–2000; invalid values fail the prefetch step. See [Define local AI assets](../user-guide/local-ai-assets.md).
- `setup-commands` — `join(fromJSON(resolved-setup-commands-json), fromJSON('"\n"'))` from resolve (empty when the consumer has none; `fromJSON` supplies a real newline because expression string literals do not interpret `\n`)

Migration note for consumers: if you previously configured the consumer-facing secret name as `BUILDKITE_API_TOKEN`, rename or duplicate it as `BUILDKITE_LOGS_API_TOKEN` in repository/organization secrets.

## Cutover and rollback

**Cutover (this pilot):** the wrapper `uses` relative `./.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml` (inherits caller pin) instead of `elastic/ai-github-actions/...@main`. Consumer secret mapping and event routing are unchanged.

**Rollback:** point the wrapper job back at the previous upstream lock:

```yaml
uses: elastic/ai-github-actions/.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml@main
```

Copies in `elastic/ai-github-actions` remain for other consumers; this pilot does not deprecate or remove them.

**Integration (no live model):** fixtures and wiring checks for resolve → wrapper → lock inputs live under [`testdata/agentic/estc-pr-buildkite-detective/`](https://github.com/elastic/oblt-aw/tree/main/testdata/agentic/estc-pr-buildkite-detective) and [`tests/integration/test_estc_pr_buildkite_detective.py`](https://github.com/elastic/oblt-aw/blob/main/tests/integration/test_estc_pr_buildkite_detective.py) ([#1910](https://github.com/elastic/oblt-aw/issues/1910)).

**E2E / production status-path validation:** design lives in [agentic-workflow-testing-platform](../architecture/agentic-workflow-testing-platform.md) ([#1877](https://github.com/elastic/oblt-aw/issues/1877)). Production E2E runs on **`elastic/oblt-aw`** via [`.github/workflows/e2e-estc-pr-buildkite-detective.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/e2e-estc-pr-buildkite-detective.yml) (`workflow_dispatch` only; **not** a default PR required gate). Live happy path: intentional Buildkite failure → Buildkite-published status → agent comment (oracle asserts presence). Runs reuse one long-lived fixture PR on `e2e/estc-pr-buildkite-detective` (serialized by concurrency). See [estc-pr-buildkite-detective-e2e](../testing/estc-pr-buildkite-detective-e2e.md) ([#1911](https://github.com/elastic/oblt-aw/issues/1911)).

## References

- Client template: [obs-aw-client-template.md](obs-aw-client-template.md) — registry id `estc-pr-buildkite-detective`
- In-repo source: [`.github/workflows/gh-aw-estc-pr-buildkite-detective.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-estc-pr-buildkite-detective.md)
- In-repo lock: [`.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml)
- Shared model defaults: [`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)
- Prior upstream (rollback / other consumers): [elastic/ai-github-actions](https://github.com/elastic/ai-github-actions) — [`.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml`](https://github.com/elastic/ai-github-actions/blob/main/.github/workflows/gh-aw-estc-pr-buildkite-detective.lock.yml)
- Prior upstream documentation: [elastic.github.io/ai-github-actions](https://elastic.github.io/ai-github-actions/workflows/gh-agent-workflows/estc-pr-buildkite-detective/)
- E2E harness: [estc-pr-buildkite-detective-e2e](../testing/estc-pr-buildkite-detective-e2e.md) — live cases under [`testdata/agentic/estc-pr-buildkite-detective/cases/`](https://github.com/elastic/oblt-aw/tree/main/testdata/agentic/estc-pr-buildkite-detective/cases)
