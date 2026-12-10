# Configure a GitHub secret

## Overview

Not every agentic workflow needs repository secrets. Many workflows mint **ephemeral GitHub tokens** via [`elastic/oblt-actions/github/create-token@v1`](https://github.com/elastic/oblt-actions/tree/v1/github/create-token) instead of using long-lived secrets.

Use this guide to decide which path applies, then follow the workflow-specific doc for exact secret names.

```mermaid
flowchart TD
  A[Read workflow doc Prerequisites] --> B{Long-lived consumer secret named?}
  B -->|no| C[Use ephemeral create-token + catalog TokenPolicy]
  B -->|yes| D[Provision via observability-github-secrets]
```

## Prerequisites

- The workflow id and its doc under [docs/workflows/](../workflows/index.md).
- Permission to provision secrets through [`elastic/observability-github-secrets`](https://github.com/elastic/observability-github-secrets) when secrets are required.

## When secrets are not required

Some workflows declare **no** repository secrets. Example: [obs-aw-security-detector](../workflows/obs-aw-security-detector.md) uses an ephemeral token for issue creation because `GITHUB_TOKEN` does not trigger downstream issue events.

For these workflows you still need:

- Registration and catalog token policy ([Registering resources](../onboarding/registering-a-repository.md))
- `id-token: write` on the client `run-obs-aw-<event>` job when `create-token` is in the call chain ([Client template index](../workflows/obs-aw-client-template.md))

See [Use GitHub ephemeral tokens](use-gh-ephemeral-tokens.md) for the token-policy model.

## When repository secrets are required

1. **Read the workflow doc** — Each `docs/workflows/obs-aw-*.md` (or `docs-aw-*.md`) that needs a long-lived consumer secret states it under **Prerequisites** (consumer-facing name when it differs from the wrapper). **API / Interface** lists the wrapper `Secret:` contract. Start at [docs/workflows/README.md](../workflows/index.md). Onboarding unions those names from `config/<org-key>/workflow-registry.json` ([Consumer secrets discovery](../onboarding/registering-a-repository.md#consumer-secrets-discovery)).

2. **Provision through Observability secrets** — Do not rely only on per-repository **Settings → Secrets** unless your process explicitly allows it. Resolve the shared Terraform module in [`elastic/observability-github-secrets`](https://github.com/elastic/observability-github-secrets) (`conf/shared` / README Create Secret table), then follow that repo’s process. Registration step 7: [Registering resources](../onboarding/registering-a-repository.md).

3. **Example: workflow-specific secret** — [obs-aw-estc-pr-buildkite-detective](../workflows/obs-aw-estc-pr-buildkite-detective.md) **Prerequisites** requires consumer `BUILDKITE_LOGS_API_TOKEN` (mapped to wrapper `BUILDKITE_API_TOKEN`). Always use the consumer name for provisioning.

## Ephemeral tokens versus catalog policy

Consumer repositories use Backstage **TokenPolicy** resources in `elastic/catalog-info` for OIDC-bound `create-token` calls. That is separate from repository secrets:

- **Catalog token policy** — Backs `create-token` for installed client workflows; required for every newly registered consumer repo. See [Registering resources](../onboarding/registering-a-repository.md).
- **`workflow-token-policy` in `active-repositories.json`** — Optional explicit policy name per repo for agentic workflow `create-token` (via `aw-prelude`). See [distribute-client-workflow](../operations/distribute-client-workflow.md).
- **Platform Engineering reference** — [Ephemeral tokens / GitHub Actions](https://codex.elastic.dev/r/platform-engineering-productivity/tooling-services/services/ephemeral-github-tokens/github-actions).

## See also

- [obs-aw-security-detector](../workflows/obs-aw-security-detector.md) — no secrets pattern
- [Registering resources — step 7 (secrets)](../onboarding/registering-a-repository.md)
- [Troubleshoot an error](../troubleshooting/troubleshoot-an-error.md)
- [Use GitHub ephemeral tokens](use-gh-ephemeral-tokens.md)
