# Workflow: `gh-aw-onboard-repository`

## Overview

In-repo agent that opens registration PRs for a consumer repository from an
onboard issue. **Per-org locks** give each control-plane suffix its own Vault
TokenPolicy role (same pattern as sync/distribute):

| Org-keys | Source | Lock | Config | Vault role (sha of lock path) |
|----------|--------|------|--------|-------------------------------|
| `docs` | [`gh-aw-onboard-repository-docs.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-onboard-repository-docs.md) | `gh-aw-onboard-repository-docs.lock.yml` | `config/onboard-repository-docs.json` | `token-policy-1419ecc5976b` |
| `obs` | [`gh-aw-onboard-repository-obs.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-onboard-repository-obs.md) | `gh-aw-onboard-repository-obs.lock.yml` | `config/onboard-repository-obs.json` | `token-policy-57e2e7e12229` |
| `security` | [`gh-aw-onboard-repository-security.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-onboard-repository-security.md) | `gh-aw-onboard-repository-security.lock.yml` | `config/onboard-repository-security.json` | `token-policy-6694f8b00a76` |

Shared host steps and agent prompt live in:

- [`gh-aw-fragments/onboard-repository-host.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/onboard-repository-host.md)
- [`gh-aw-fragments/onboard-repository-prompt.md`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/gh-aw-fragments/onboard-repository-prompt.md)

Issue form label `oblt-aw/onboard/repository` is handled by
[`onboard-repository-route.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/onboard-repository-route.yml),
which dispatches `oblt-aw-onboard-docs`, `oblt-aw-onboard-obs`, or
`oblt-aw-onboard-security`.
[`onboard-phase2-ready`](onboard-phase2-ready.md) uses the same event types.

## Triggers

- `repository_dispatch` `oblt-aw-onboard-docs` / `oblt-aw-onboard-obs` /
  `oblt-aw-onboard-security` (`client_payload.issue_number`) from the route
  workflow or Phase 2 poller

## Phases

| Phase | Starts when | Opens |
|------:|-------------|-------|
| **1 — Catalog** | Phase 1 checkbox on submit; route dispatches | `elastic/catalog-info` (consumer TokenPolicy, step **2e** allowlists, **org onboard** TokenPolicy selector) |
| **2 — Remaining** | `onboard-phase2-ready` or human checks Phase 2; route/poller dispatches | registration, settings, secrets, CODEOWNERS, Renovate |

Phase 2 host gate: Phase 1 selectors on catalog-info `main` (including
`token-policy-oblt-aw-onboard-repository-<onboard-suffix>.yaml`; sync /
distribute / settings still use `docs`→`obs` until `-docs` entrypoints exist),
merged Phase 1 catalog PR, then Vault remint of **this org’s** onboard role
against the consumer.

## See also

- [Onboard a repository](../user-guide/onboard-a-repository.md)
- [Registering resources](../onboarding/registering-a-repository.md)
- [Onboard Phase 2 ready](onboard-phase2-ready.md)
