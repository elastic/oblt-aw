# Workflow: `aw-resolve-agentic-assets.yml`

## Overview

Source file: [.github/workflows/aw-resolve-agentic-assets.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-resolve-agentic-assets.yml)

Resolves consumer agentic assets for **one** `gh-aw-*` invocation: [`apm.yml`](https://github.com/microsoft/apm) / `x-oblt-aw` blocks, workflow-specific consumer files (for example `.oblt-aw.autodocignore`), and platform baseline instructions. Call this reusable immediately before each job that `uses` an upstream agentic workflow lock file. Consumer files come from the repository default branch (or an explicit trusted `consumer-ref`); they are never read from an unreviewed pull request head.

Resolver scripts and `config/` check out together at `job.workflow_sha` (this reusable’s commit), matching the consumer pin for promote/rollback. Production `@v0` does not read tip-of-`main` registration; new AI-assets / token-policy rows apply there only after promote (development `@main` already tracks tip).

CI enforces the contract via [scripts/validate_aw_workflow_resolve_agentic_assets.py](https://github.com/elastic/oblt-aw/blob/main/scripts/validate_aw_workflow_resolve_agentic_assets.py): every local `*-aw-*` workflow with at least one `gh-aw-*` call must invoke `aw-resolve-agentic-assets.yml` at least once per agent job (for example `obs-aw-autodoc.yml` uses two resolve jobs for audit and fix).

Wrappers that only gate or run scripts (for example `obs-aw-security-injection-detector.yml`) do not call this workflow.

The reusable workflow job id is `resolve-agentic-assets`. Route wrappers typically call it from a job named `resolve-apm-assets`.

## Contract

### Inputs

| Input | Type | Default | Purpose |
|-------|------|---------|---------|
| `workflow-basename` | string | (required) | Basename of the calling wrapper; used to resolve org key and registry workflow id for `x-oblt-aw.<org-key>.workflows.<id>` selection |
| `org-key` | string | `""` | Consuming org for shared common basenames (for example `docs` when Docs opts into `obs-aw-dependency-review`). Empty falls back to the implementation-org preference from the basename prefix |
| `platform-additional-instructions` | string | `""` | Framework baseline text for this agent invocation (prepended before repo APM instructions) |
| `platform-inputs-json` | string | `"{}"` | JSON object of platform inputs; APM `inputs` override per key |
| `install-apm-packages` | boolean | `true` | Run [`microsoft/apm-action`](https://github.com/microsoft/apm-action) when `apm.yml` is present (installs the APM CLI and runs `apm install`) |
| `consumer-ref` | string | `""` | Optional trusted git ref/SHA for the consumer checkout. Automerge and dependency-review pass `pull_request.base.sha` so authorize/approve / max-merge-ready-risk policy matches the PR base. Empty checks out the repository **default branch** so `apm.yml` and instruction files are never read from an unreviewed PR head |

The APM CLI version comes from the framework pin in [`.apm.version`](https://github.com/elastic/oblt-aw/blob/main/.apm.version) (sparse-checked out with the resolver). Dependabot updates the matching PyPI pin in [`.apm-cli-pin/requirements.txt`](https://github.com/elastic/oblt-aw/blob/main/.apm-cli-pin/requirements.txt); [`.github/workflows/aw-sync-apm-version.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-sync-apm-version.yml) copies that version into `.apm.version`.

Private GitHub dependencies use one of two auth paths during `apm install`:

- When `ai-assets-token-policy` is set for the consumer repository in `config/<org>/active-repositories.json`, the workflow mints an ephemeral token via `elastic/oblt-actions/github/create-token@v1` and passes it to `apm-action` as `github-token` (forwarded internally as `GITHUB_APM_PAT`). That value must be a **per-repo** catalog TokenPolicy bound to the consumer’s caller `workflow_ref` (not a shared `job_workflow_ref` on this public reusable). See [Use GitHub ephemeral tokens — AI-assets TokenPolicy](../admin-guide/use-gh-ephemeral-tokens.md#ai-assets-tokenpolicy).
- When `ai-assets-token-policy` is empty, `github-token` falls back to the job `GITHUB_TOKEN` (`contents: read`), which is sufficient for same-repository private path dependencies.

Python setup for the resolver keeps `python-version: "3.14"` and installs `requirements-runtime.txt` with `pip install --no-cache-dir --no-binary=:all:` (PyPI sdists only). This job does not use Actions `cache: pip`, because that cache is scoped to the **calling** repository for a reusable workflow.

If `apm install` fails (invalid skill path, private clone auth, malformed manifest, and so on), the install step emits a workflow warning and continues. Asset resolution still runs so downstream agent jobs are not blocked by APM package install alone.

The `workflow-token-policy` field (exposed to route workflows as `shared-token-policy` via `aw-prelude`) is separate and covers agentic workflow `create-token` steps, not APM package clones.

### Outputs

| Output | Description |
|--------|-------------|
| `apm-manifest-present` | Consumer has `apm.yml` / `apm.yaml` |
| `apm-extension-present` | Manifest contains `x-oblt-aw` |
| `asset-source` | `none`, `common`, `workflow`, or `inner-workflow` |
| `resolved-additional-instructions` | Merged framework fragments, platform, APM, and consumer-side instructions |
| `resolved-inputs-json` | Merged platform + APM inputs (includes `model` when set in APM; wrappers pass it through to locks that declare a `model` input) |
| `resolved-setup-commands-json` | JSON array of shell commands from the selected asset block (`setup-commands` inline string/list and optional `setup-commands-file`) |
| `resolved-instruction-layers-json` | JSON object listing which fragment ids and inline/auto layers were appended (`org-key`, `workflow-id`, `workflow-basename`, `layers`) |
| `resolved-dependency-review-policy-json` | Single-line JSON for `workflows.dependency-review.policy` when resolving dependency-review (`max-merge-ready-risk`, `require-ready-for-review`); empty object `{}` for other workflows |

Instruction merge order and framework fragment layout: [instruction fragments](../architecture/instruction-fragments.md). Consumer `apm.yml` contract: [APM agentic assets](../architecture/apm-agentic-assets.md).

### Typical caller pattern

Place each `resolve-apm-assets` job **immediately before** the `gh-aw-*` job it feeds, after any prerequisite gates (verify, discover, evaluate-trigger, etc.). Use the **same `if` expression** on resolve and agent so APM install/resolution runs only when the agent will.

```yaml
jobs:
  run-aw-prelude:
    uses: ./.github/workflows/aw-prelude.yml
    with:
      org-key: obs
      control-plane-workflows: '["obs-aw-example.yml"]'

  # ... optional intermediate jobs (verify, discover, menu scripts, etc.) ...

  resolve-apm-assets:
    needs: [run-aw-prelude]  # plus any jobs the agent also needs
    if: >-
      fromJSON(needs.run-aw-prelude.outputs.proceed-by-workflow)['obs-aw-example.yml'] == 'true' &&
      <same conditions as the agent job below>
    uses: ./.github/workflows/aw-resolve-agentic-assets.yml
    with:
      workflow-basename: obs-aw-example.yml
      platform-additional-instructions: |
        Platform prompt for this agent invocation.

  agent:
    needs: [run-aw-prelude, resolve-apm-assets]  # resolve must be a direct dependency
    if: >-
      fromJSON(needs.run-aw-prelude.outputs.proceed-by-workflow)['obs-aw-example.yml'] == 'true' &&
      <same conditions as resolve-apm-assets>
    uses: ./.github/workflows/gh-aw-example.lock.yml
    with:
      additional-instructions: ${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}
      # APM inputs.model when set; otherwise framework default (obs-defaults).
      model: ${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json).model || 'gpt-5.3-codex' }}
```

Examples with upstream gates: [obs-aw-automerge.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge.yml) (resolve after verify + dependency collection), [obs-aw-resource-not-accessible-by-integration-detector.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-resource-not-accessible-by-integration-detector.yml) (resolve after discover). Multi-agent wrappers use one resolve job per `gh-aw-*` invocation — see [obs-aw-autodoc.yml](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-autodoc.yml).

## References

- [APM manifest schema](https://microsoft.github.io/apm/reference/manifest-schema/) — official `apm.yml` format and vendor extension fields
- [APM agentic assets architecture](../architecture/apm-agentic-assets.md)
- [Agentic Workflow Prelude](aw-prelude.md)
- [scripts/agentic_assets_resolver.py](https://github.com/elastic/oblt-aw/blob/main/scripts/agentic_assets_resolver.py) — importable library (APM + consumer config)
- [scripts/resolve_agentic_assets_cli.py](https://github.com/elastic/oblt-aw/blob/main/scripts/resolve_agentic_assets_cli.py) — GitHub Actions CLI entrypoint
