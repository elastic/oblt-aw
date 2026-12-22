# Define local AI assets

## Overview

Agentic workflows ship with framework defaults. In your **target repository**, you can add local AI assets so agents get repo-specific instructions, setup commands, and (optionally) APM packages before they run.

Declare those assets in [`apm.yml`](https://github.com/microsoft/apm) at the repository root, under the `x-oblt-aw` extension. When an enabled agentic workflow runs, [aw-resolve-agentic-assets](../workflows/aw-resolve-agentic-assets.md) reads that file from your repo and resolves instructions, inputs, and setup commands for the agent job.

You do **not** need `apm.yml` to enable workflows from the Control Plane dashboard. Add it only when you want to customize behavior for your repository. For consumer-defined cron agents, see [Run your own scheduled automations](run-scheduled-automations.md).

Schema, precedence, and runtime detail: [APM agentic assets](../architecture/apm-agentic-assets.md).

## Prerequisites

- The repository is registered and client triggers are installed ([Onboard a repository](onboard-a-repository.md)).
- The agentic workflow you care about is enabled on the Control Plane dashboard ([Enable or disable an agentic workflow](enable-a-new-workflow.md)).
- You know your **org key** (`obs`, `docs`, …) and the workflow **id** from that org’s registry (for example `agent-suggestions`, `autodoc`). Dashboard gating uses compound ids such as `obs:agent-suggestions`; keys under `x-oblt-aw.<org-key>.workflows` use the short id only.

## What you can set

Under `x-oblt-aw.<org-key>`, each org block needs a `common` section. Optional `workflows.<id>` (and `inner-workflows.<basename>`) blocks **replace** `common` for that run — they do not merge field-by-field.

| Asset | Where | Effect |
|-------|--------|--------|
| Extra agent instructions | `inputs.additional-instructions` or `inputs.additional-instructions-file` | Appended after framework and platform prompts |
| Local Markdown fragments | `<org-key>.fragments` + `additional-instructions-fragments` | Ordered fragment files, then inline instructions |
| Setup shell | `setup-commands` and optional `setup-commands-file` | Runs in the consumer checkout before the agent engine |
| Agent model | `inputs.model` | Overrides the framework default for in-repo locks (see [Choose a model](#choose-a-model-for-your-workflow)) |
| Workflow inputs | other keys under `inputs` | Overrides platform inputs per key (for example `lookback-window` for autodoc or `buildkite-log-tail-lines` for the Buildkite detective) |
| Automerge policy | `workflows.automerge.policy` | Extra trigger labels, author mode, fork mode, optional `all-files` path allow/deny, optional UTC weekday merge-time allow-list, and optional `wait-for-enabled-automerge` hold (approve/arm may proceed while merge waits) (guide: [Configure Automerge](configure-automerge.md); schema: [Automerge services](automerge-services.md#consumer-policy-apmyml); how-to: [Automerge any PR based on conditions](automerge-any-pr.md); journeys: [Automerge user journeys](automerge-user-journeys.md)) |
| Dependency Review policy | `workflows.dependency-review.policy` | `max-merge-ready-risk` ceiling for `oblt-aw/ai/merge-ready` (`low`, `low-to-moderate`, `moderate`; default when omitted: `low-to-moderate`) and optional `require-ready-for-review` (default `false`; guide: [Configure Dependency Review](configure-dependency-review.md)) |
| PR Risk Classifier policy | `workflows.pr-risk-classifier.policy` | Actuation knobs for label behavior and authz (`trigger-labels`, `mode`, `max-risk-for-label`, `authors`, `forks`; defaults documented below). Risk-band definitions remain Markdown-only (guide: [Get a risk classification for any PR](pr-risk-classifier.md)). |
| APM packages | top-level `dependencies.apm` | Installed with `apm install` when `apm.yml` is present |

## Steps

1. **Add or edit `apm.yml` at the repository root** — Include `x-oblt-aw.version: 1` and an org block for your fleet. Keep `common` for shared guidance; add `workflows.<id>` only when one workflow needs different assets.

2. **Put shared guidance in `common`** — Use this for setup and instructions that apply to every agentic workflow in that org when no per-workflow override exists.

3. **Override per workflow when needed** — If you define `workflows.<id>`, that block is used **instead of** `common` for that workflow (full override). Copy any shared setup or instructions you still need into the override. For wrappers that share one dashboard row, use `inner-workflows.<wrapper-basename>` the same way (full override of the parent workflow block).

4. **Optional: local fragments** — Map fragment ids to repo-relative Markdown paths under `<org-key>.fragments`, then list those ids in `additional-instructions-fragments` on the asset block you want. For `obs:repo-scheduled`, you can also set `additional-instructions-fragments` on a single `automations[]` entry so that skill text applies only to that automation.

5. **Commit on the default branch** — Resolve always reads `apm.yml` and instruction files from the repository default branch (or a trusted override such as the PR base SHA for Automerge / Dependency Review). Changes on an open PR do not affect agents until they merge. After merge, trigger the agentic workflow (or wait for its normal event) and confirm the agent followed the new guidance.

## Choose a model for your workflow

In-repo Observability agent locks default to the model in
[`.github/workflows/gh-aw-fragments/obs-defaults.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/obs-defaults.md)
(`gpt-5.3-codex` today). Set `inputs.model` in `apm.yml` when you want a different
model for your repository.

| Level | When to use |
|-------|-------------|
| Omit `inputs.model` | Keep the framework default |
| `common.inputs.model` | Same model for every agentic workflow in that org that has no workflow override |
| `workflows.<id>.inputs.model` | One workflow only (full block override of `common`) |
| `inner-workflows.<basename>.inputs.model` | One wrapper when several wrappers share a registry id |

Precedence for the selected asset block is unchanged:
`inner-workflows` > `workflows.<id>` > `common`. Within that block, APM
`inputs.model` overrides any platform input of the same name. If the key is
omitted, the wrapper passes the framework default into the lock.

| `inputs.model` value | Behavior |
|----------------------|----------|
| Omitted | Framework default (`gpt-5.3-codex` from obs-defaults) |
| Non-empty string | That model is passed to the lock; gh-aw rejects unsupported ids at agent runtime |
| Empty or non-string | Resolve fails early with a clear error |

Example — org-wide override under Observability:

```yaml
x-oblt-aw:
  version: 1
  obs:
    common:
      inputs:
        model: gpt-4.1
```

Example — only Dependency Review:

```yaml
x-oblt-aw:
  version: 1
  obs:
    common:
      inputs:
        additional-instructions: |
          Shared repo guidance.
    workflows:
      dependency-review:
        inputs:
          model: gpt-4.1
          additional-instructions: |
            Shared repo guidance.
            Focus on lockfile and CVE notes.
```

Workflows that still call upstream locks outside this repository may not accept
`model` yet; those routes keep their lock-baked default until the upstream lock
exposes the input.

## Minimal example

Repository-wide Observability guidance, plus a full override for `agent-suggestions`:

```yaml
name: my-service
version: 1.0.0

x-oblt-aw:
  version: 1
  obs:
    fragments:
      repo-conventions: .github/ai/fragments/repo-conventions.md
    common:
      setup-commands:
        - ./scripts/ai-bootstrap.sh
      additional-instructions-fragments:
        - repo-conventions
      inputs:
        additional-instructions: |
          Prefer existing package managers and CI scripts in this repository.
    workflows:
      agent-suggestions:
        setup-commands:
          - ./scripts/ai-bootstrap.sh
        inputs:
          additional-instructions: |
            Overrides obs.common for agent-suggestions only.
            Focus suggestions on CI and Buildkite failures.
```

Optional APM package dependencies (skills, plugins, MCP servers) use the standard APM `dependencies.apm` list in the same file. Private GitHub packages need a **per-repo** `ai-assets-token-policy` in `config/<org-key>/active-repositories.json` (maintainer change; catalog TokenPolicy bound to that consumer’s caller `workflow_ref` — see [AI-assets TokenPolicy](../admin-guide/use-gh-ephemeral-tokens.md#ai-assets-tokenpolicy)); otherwise install uses the job `GITHUB_TOKEN`.

### Dependency Review policy (`max-merge-ready-risk`, `require-ready-for-review`)

Under `x-oblt-aw.<org-key>.workflows.dependency-review.policy`, set **`max-merge-ready-risk`** to the highest overall risk band that may receive `oblt-aw/ai/merge-ready`. Set **`require-ready-for-review: true`** when Dependency Review should run only after the PR is marked ready (default `false` keeps drafts eligible). Omit the policy block to keep both defaults (`low-to-moderate` ceiling; drafts allowed). Operator guide: [Configure Dependency Review](configure-dependency-review.md). Workflow contract: [obs-aw-dependency-review](../workflows/obs-aw-dependency-review.md#consumer-risk-ceiling-apmyml).

### PR Risk Classifier policy and Markdown risk levels

Under `x-oblt-aw.<org-key>.workflows.pr-risk-classifier.policy`, set actuation knobs only:

| Key | Default when unset | Meaning |
| --- | --- | --- |
| `trigger-labels` | `[]` | Allowlisted Automerge trigger labels |
| `mode` | `comment-only` | `comment-only` or `apply-label` |
| `max-risk-for-label` | `low` | Highest verdict that may receive a label (`low` / `medium` / `high`) |
| `authors` | `{ mode: allow-list, allow-list: [] }` | Author gate for classification (`allow-list` or `author-association`). Control-plane bots are always allowed. |
| `forks` | `{ mode: disabled }` | Fork gate for classification (`disabled` or `author-association` with `author-associations` values). |

Resolve exports these actuation/authz knobs to wrapper gates as `mode`, `max-risk-for-label`, `authors-json`, and `forks-json` inputs.

Define what each risk band means in Markdown via `additional-instructions` / `additional-instructions-fragments` (not YAML). Assets resolve from the PR **base** SHA (`consumer-ref`), never the PR head. Operator guide: [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md). Workflow contract: [obs-aw-pr-risk-classifier](../workflows/obs-aw-pr-risk-classifier.md).

### Buildkite detective log depth

For `estc-pr-buildkite-detective`, set how many trailing log lines each failed Buildkite job writes under `/tmp/gh-aw/buildkite-logs/`:

| Key | Default | Allowed |
|-----|---------|---------|
| `buildkite-log-tail-lines` | `150` | integer from `1` to `2000` |

Omit the key to keep the default. Non-integers, values below `1`, or values above `2000` fail the prefetch step with a clear error (they are not clamped).

Example (org key is your fleet; `endpoint-dev` uses `security`):

```yaml
x-oblt-aw:
  version: 1
  obs:
    common: {}
    workflows:
      dependency-review:
        policy:
          max-merge-ready-risk: moderate
          require-ready-for-review: true
```

```yaml
x-oblt-aw:
  version: 1
  security:
    common: {}
    workflows:
      estc-pr-buildkite-detective:
        inputs:
          buildkite-log-tail-lines: 500
```

## Check that it applied

1. Open the GitHub Actions run for the agentic workflow in your repository.
2. Find the resolve job (often named `resolve-apm-assets`) that calls `aw-resolve-agentic-assets`.
3. Confirm it saw your manifest (`apm-manifest-present` / `apm-extension-present`) and that `asset-source` is `common`, `workflow`, or `inner-workflow` as you expect (`none` means the org block did not apply).

If `apm install` fails, the resolve job warns and continues; instruction resolution still runs. Fix the package path or token policy if agents need those packages.

## References

- [APM agentic assets](../architecture/apm-agentic-assets.md) — full structure, precedence, and schema
- [APM manifest schema](https://microsoft.github.io/apm/reference/manifest-schema/) — official `apm.yml` format
- [Configure Automerge](configure-automerge.md) — Automerge policy how-to
- [Configure Dependency Review](configure-dependency-review.md) — `max-merge-ready-risk` how-to
- [Configure the PR risk classification agentic workflow](configure-pr-risk-classifier.md) — PR Risk Classifier policy how-to
- [Enable or disable an agentic workflow](enable-a-new-workflow.md)
- [Get a risk classification for any PR](pr-risk-classifier.md) — PR Risk Classifier enablement
- [Resolve agentic assets](../workflows/aw-resolve-agentic-assets.md) — reusable workflow contract
- [Run your own scheduled automations](run-scheduled-automations.md) — consumer-defined cron via `obs:repo-scheduled`
