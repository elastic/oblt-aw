# When to release

## Overview

After you merge to `main`, some production consumers still run the last promoted pin (today `@v0`). Others already read tip of `main` for specific checkouts. Use this page to decide whether a change needs **promote** (`aw-release-promote`) or whether merge to `main` is enough.

Development repos (`pin-class: development`, including `elastic/oblt-aw`) always call `@main`, so they see tip without promote. This page is about **production** repos.

How promote and rollback work: [Release](../knowledge-base/release.md) and [Release model](../operations/release-model.md).

## Two layers

Production consumers do not resolve every file from `@v0`. There are two layers:

1. **Caller pin** — installed triggers call `elastic/oblt-aw/...@v0` (or `@main` for development). Relative routes such as `uses: ./.github/workflows/obs-aw-automerge.yml` inherit that pin. That decides which **workflow YAML** (and relative locks) run.
2. **Nested checkout** — a job may then check out scripts or `config/` at either:
   - `job.workflow_sha` — same commit as the caller pin (promote required for tip changes)
   - hard-coded `ref: main` — tip of `main` on every run (merge is enough for those artifacts)

```mermaid
flowchart TB
  subgraph consumer [Production consumer]
    T["trigger-*-aw-*.yml\nuses: …@v0"]
  end
  subgraph pin [Pin-aligned — needs promote]
    E["Event orchestrator + relative routes\nworkflow YAML / locks at @v0"]
    P["aw-prelude / aw-resolve-agentic-assets\nobs-aw-repo-scheduled\ncheckout ref: job.workflow_sha"]
    C["config/ and scripts at promoted SHA\nactive-repositories, token policies, registry"]
  end
  subgraph tip [Tip main — merge enough]
    A["Automerge collection gate\ncollections JSON + gate scripts\nref: main"]
    D["Dashboard audit scripts\nref: main"]
    O["Other helpers that hard-code ref: main\nsee table below"]
  end

  T --> E
  E --> P
  P --> C
  E --> A
  E --> D
  E --> O
```

## Decision table

| Change or process | What production reads | Promote needed? |
|-------------------|----------------------|-----------------|
| New or updated row in `config/<org>/active-repositories.json` (onboard / token policies / `pin-class`) | Prelude and resolve-agentic-assets at `job.workflow_sha` | **Yes** |
| Workflow registry / maturity used by prelude enablement | Same pin-aligned config checkout | **Yes** |
| Prelude, resolve-agentic-assets, or repo-scheduled **scripts** | `job.workflow_sha` | **Yes** |
| Event orchestrator or route **workflow YAML** (including sparse-checkout path lists) | Caller `@v0` / relative `./` | **Yes** |
| In-repo GH-AW locks invoked with relative `./` | Caller pin | **Yes** |
| Client trigger template bodies for existing production installs | Distribute from `pointers.current.sha` after promote | **Yes** (tip-only template redistributes skip production until promote; `force` / registration do not switch bodies to tip of `main`) |
| Automerge collections JSON and gate helpers already in the `@v0` sparse checkout (tip `main` checkout) | Automerge gate checkout `ref: main` | **No** for those artifacts |
| Fleet overlay fields (`suspended`, `content-deny-rules`) once the Automerge gate on `main` enforces them | Same tip `main` checkout | **No** — only after that enforcement is merged to `main` (for example [#2796](https://github.com/elastic/oblt-aw/pull/2796)); until then those fields are not a live freeze |
| New Automerge sparse-checkout **path** not yet on the promoted workflow YAML | Workflow YAML still from `@v0` | **Yes** (or keep logic inside an already-listed module) |
| Dashboard audit scripts (`aw-dashboard-audit.yml`) | `ref: main` | **No** |
| Allowed-authors / enabled-workflows loaders that check out `elastic/oblt-aw` at `main` | `ref: main` | **No** |
| Docs / security route helpers that hard-code `ref: main` for scripts | `ref: main` | **No** |
| Distribute / Control Plane dashboard sync (jobs on `elastic/oblt-aw`) | Tip of framework `main` when those entrypoints run | N/A (not consumer-pinned) |

## Common cases

| Goal | Promote? |
|------|----------|
| Onboard a new **production** repository so prelude sees its registration and token policy | **Yes** |
| Turn on a fleet Automerge suspend or content-deny hold | **No** only after the Automerge gate on `main` enforces those fields (for example after [#2796](https://github.com/elastic/oblt-aw/pull/2796) merges); then merge the collections JSON (and any tip gate helpers). Until then, do not treat those fields as a live freeze |
| Ship a breaking or YAML-level Automerge / prelude change | **Yes** |
| Fix a script that production already loads from tip `main` | **No** |
| Refresh production trigger file **bodies** after a template edit | **Yes** — promote so `pointers.current.sha` includes the template edit. `force` / registration can bypass the tip-only skip gate, but production bodies still come from `pointers.current.sha`, not tip of `main` |

First install of trigger files into a **newly registered** production repo can happen before promote, but those triggers still call `@v0` and still get template bodies from the current production pin SHA. Runtime lookup of that repo in pin-aligned `active-repositories.json` still needs the registration on the promoted SHA.

## Pin-aligned checkouts (promote)

These reusables check out `elastic/oblt-aw` at `job.workflow_sha` so scripts and `config/` stay lockstep with the consumer pin:

- [`aw-prelude.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-prelude.yml)
- [`aw-resolve-agentic-assets.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-resolve-agentic-assets.yml)
- [`obs-aw-repo-scheduled.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-repo-scheduled.yml)

## Tip `main` checkouts (merge enough for those artifacts)

Verified hard-coded `repository: elastic/oblt-aw` + `ref: main` surfaces (production still uses `@v0` for the **caller** workflow YAML):

- Automerge PR and deferred routes — collections config and gate helpers ([`obs-aw-automerge.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge.yml), [`obs-aw-automerge-deferred.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/obs-aw-automerge-deferred.yml))
- [`aw-dashboard-audit.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/aw-dashboard-audit.yml)
- [`get-enabled-workflows.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/get-enabled-workflows.yml)
- [`load-allowed-authors.yml`](https://github.com/elastic/oblt-aw/blob/main/.github/workflows/load-allowed-authors.yml)
- Selected docs and security route helpers that check out scripts from `main` (for example docs AI-menu wrappers and several `obs-aw-security-*-detector` / superseder routes)

When you add a new hard-coded `ref: main` checkout, update this list in the same change set.

## Related

- [Release](../knowledge-base/release.md) — promote train overview
- [Release model](../operations/release-model.md) — pins, promote, and rollback runbook
- [distribute-client-workflow](../operations/distribute-client-workflow.md) — how `@v0` lands in consumer triggers
- [Registering resources](../onboarding/registering-a-repository.md) — onboard registration contract
