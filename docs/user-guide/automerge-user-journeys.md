---
navigation_title: Automerge any PR based on conditions
description: Enable Automerge for any pull request when all-files and consumer policy conditions match — labels, authors, forks, paths, and weekdays.
applies_to: {}
---

# Automerge any PR based on conditions

## Overview

Use this guide when you want Automerge for **any** pull request whose paths and policy match your conditions — not only Dependabot-style collection bumps. Typical cases are risk-labeled human work or automation PRs outside a specific dependency collection.

That path needs:

1. Parent Automerge and the **All files (non-dependency)** collection (`all-files`) on the Control Plane dashboard.
2. An effective trigger label on the PR — by default that is `oblt-aw/ai/merge-ready`. Optional consumer policy in root `apm.yml` only when you want extra labels, authors, forks, paths, or weekdays.

The **control plane** only turns features on or off. Optional label, author, fork, path, and weekday rules live in your repository under `x-oblt-aw.<org>.workflows.automerge.policy` in `apm.yml`. Full configuration guide: [Configure Automerge](configure-automerge.md). Schema detail stays in [Choose Automerge dependency collections](automerge-services.md#consumer-policy-apmyml). Production pilot enablement is tracked in [#2571](https://github.com/elastic/oblt-aw/issues/2571).

Prefer a **specific** dependency collection when both that collection and `all-files` match the changed paths. For Dependabot-style bumps, start with [Automerge dependency PRs](automerge-dependency-prs.md). Leave `all-files` off until you agree who may apply the trigger label (and any custom policy).

```mermaid
flowchart TD
  A[Maintainer enables obs:automerge + all-files] --> B[Optional: commit apm.yml automerge.policy]
  B --> C[PR opened or updated]
  C --> D{Effective trigger label present?}
  D -->|no| Z[Skip Automerge]
  D -->|yes| E{Author and fork policy pass?}
  E -->|no| Z
  E -->|yes| F[Autoapprove]
  F --> G[Squash-merge or arm / deferred]
```

## Prerequisites

- The repository is onboarded and Automerge client triggers are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md)).
- If you add custom policy, you know your org key (for example `obs`) for the `x-oblt-aw.<org>` block in root `apm.yml` ([Define local AI assets](local-ai-assets.md)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Parent Automerge and collection checkboxes | You via Control Plane dashboard |
| Optional `apm.yml` automerge policy (labels, authors, forks) | You in the consumer repository |
| Applying an effective trigger label | Maintainer, [Dependency Review](dependency-review.md), or [PR Risk Classifier](pr-risk-classifier.md) |
| Approve, merge, and deferred retry | Framework Automerge route |

## Journey 1 — Enable non-dependency Automerge

Goal: turn on `all-files` and prove a merge with the default gates (Vault-applied trigger label; list extra label actors in `apm.yml` only if a human or non-Vault bot must apply the label).

1. **Confirm Automerge clients exist** — Your repo should already have the pull-request and frequent-schedule Automerge triggers from onboarding. If Automerge is missing from the dashboard, finish onboarding first.
2. **Optional: customize policy in root `apm.yml`** — Only if you need extra trigger labels, authors, or fork rules. Put them under `x-oblt-aw.<org>.workflows.automerge.policy` on the default branch (or the branch Automerge reads as the PR **base**). If you omit `policy`, defaults apply: `oblt-aw/ai/merge-ready` only, forks disabled, authors allow-list with control-plane bots and no consumer extras. For custom labels, authors, or forks, use the journeys below.
3. **Enable the parent toggle** — On the Control Plane dashboard, check **Automerge** (`obs:automerge`).
4. **Enable All files (non-dependency)** — Check the indented **All files (non-dependency)** collection (`obs:automerge:all-files`). It is off by default.
5. **Wait for the next PR event** — Checkbox edits do not start Automerge by themselves. Open or label a PR, or update an existing one, to exercise the path.

Optional `apm.yml` snippet (custom trigger label only):

```yaml
x-oblt-aw:
  version: 1
  obs:
    common: {}
    workflows:
      automerge:
        policy:
          trigger-labels:
            - my-team:merge-ready
```

`oblt-aw/ai/merge-ready` remains effective even when you omit it from the list.

## Journey 2 — Customize trigger labels

Goal: Automerge when your repo’s label is present, not only merge-ready.

1. **In root `apm.yml`, list extra labels under `workflows.automerge.policy.trigger-labels`** — Each listed label is added to the effective set. Omitting `oblt-aw/ai/merge-ready` does not remove it.
2. **Decide who applies the label** — By default only the Vault app is a trusted label actor (Dependency Review with token policy). To allow a maintainer hand-label, `github-actions[bot]` (fork / classifier fallback), or another bot, list them under `workflows.automerge.policy.label-actors.allow` on the PR base. Automerge does not invent labels; it checks presence and who applied the latest `labeled` event.
3. **Prove with a labeled PR** — Open a non-draft PR that should use `all-files`, apply one effective label, and confirm approve/merge (or arm when checks are still pending).

## Journey 3 — Customize authors

Goal: allow non-bot authors (or named extras) without opening Automerge to everyone.

Defaults when `policy` (or `authors`) is omitted: control-plane bots from [`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) only, plus an empty consumer allow-list.

Set these under `x-oblt-aw.<org>.workflows.automerge.policy` in root `apm.yml`.

### Allow-list extras

Use when a few logins should pass in addition to control-plane bots:

```yaml
policy:
  authors:
    mode: allow-list
    allow-list:
      - some-trusted-bot[bot]
```

### Author association

Use when same-repo (or allowed-fork) authors with a matching GitHub `author_association` should pass:

```yaml
policy:
  authors:
    mode: author-association
    author-associations:
      - MEMBER
      - OWNER
```

Control-plane bots remain allowed in both modes.

## Journey 4 — Customize forks (trusted contributor forks)

Goal: allow fork PRs when association matches (for example Elastic employee forks).

**Supported human path today for end-to-end approve/merge:** same-repository branches. Fork `pull_request` cannot mint Vault OIDC, so the PR path soft-skips verify mint and does **not** approve or merge forks ([#2716](https://github.com/elastic/oblt-aw/issues/2716), [#2717](https://github.com/elastic/oblt-aw/pull/2717)).

**MEMBER fork completion** runs on the **frequent schedule** lane once policy allows forks: discover eligible labeled forks, mint Vault, re-validate (including private-org membership), approve as Vault, then squash-merge ([#2728](https://github.com/elastic/oblt-aw/issues/2728)). Both the `authors` and `forks` gates must pass.

1. **Keep the default while you prove same-repo** — Default `forks.mode` is `disabled` (same-repository PRs only).
2. **In root `apm.yml`, switch to author-association when needed** under `workflows.automerge.policy`:

```yaml
policy:
  forks:
    mode: author-association
    author-associations:
      - MEMBER
      - OWNER
```

3. **Expect fail-closed otherwise** — Forks with a non-matching association, or forks while mode is `disabled`, skip Automerge. On the PR path, policy-matching forks stay green without approve/merge. Apply an effective trigger label so the frequent schedule can pick the fork up.

See [Automerge routing](../routing/automerge-routing.md) and [Automerge deferred (schedule)](../workflows/obs-aw-automerge-deferred.md).

## Journey 5 — Prove a PR can Automerge

Goal: end-to-end happy path after `all-files` is enabled (custom `apm.yml` policy only if you added it).

Use a **same-repository** branch for this journey. Policy-matching **forks** stay green on `pull_request` without approve/merge (no OIDC for Vault); the frequent schedule completes them after an effective trigger label (Journey 4).

1. Open a **non-draft** same-repo PR whose changed paths fall through to `all-files` (not a more specific enabled collection you did not intend).
2. Ensure the author and fork rules pass (defaults, or your `apm.yml` policy if you set one).
3. Apply at least one **effective** trigger label (`oblt-aw/ai/merge-ready` and/or a label from `trigger-labels`).
4. Let required checks run. Automerge may squash-merge immediately when GitHub’s merge API accepts the head, or **arm** the PR for deferred merge on the frequent schedule when checks are still pending.
5. Confirm success: approving review from Automerge, then merged or armed (bot comment with `obs-aw-automerge:armed`), not a dependency-collection skip comment.

## Journey 6 — Fail-closed (intentional skip)

Goal: confirm Automerge does **not** approve or merge when a gate fails.

Try one of these, then check Actions and PR comments:

| Situation | What you should see |
|-----------|---------------------|
| No effective trigger label | Verify soft-skips quietly (Actions log only; no PR comment, even if author/fork would also fail); no approve/merge |
| Draft PR | Verify skips |
| Untrusted fork (`forks.mode: disabled` or association mismatch) | Verify skips |
| Policy-allowed fork on `pull_request` (no OIDC) | Verify soft-skips Vault mint and sets `proceed=false`; check stays green without approve/merge (schedule may complete later) |
| Parent Automerge off, or `all-files` off for a non-dependency PR | Collection gate skip comment (`obs-aw-automerge:dependency-collection-gate`); downstream jobs do not run |
| Stale head after new pushes | Merge path re-checks live head and labels; outdated armed markers do not merge the new head |

Fix the failing gate, then re-run by labeling, synchronizing, or reopening the PR.

## Outcome matrix

| Parent `obs:automerge` | `all-files` | Effective trigger label | Typical result for a non-dependency PR |
|------------------------|-------------|-------------------------|----------------------------------------|
| Off | any | any | Skip Automerge |
| On | Off | any | Collection gate skip (unless a specific enabled collection matches instead) |
| On | On | Missing | Verify skip (no approve/merge) |
| On | On | Present, checks pending | Approve, then arm / deferred merge |
| On | On | Present, merge API ready | Approve + merge (default squash; see `merge-method` in [consumer policy](automerge-services.md#consumer-policy-apmyml)) |

### Use a merge commit for main→staging syncs

Goal: keep Dependabot/Renovate on squash while a scoped sync PR uses a merge commit so staging retains main’s history.

1. Allow merge commits on the target branch in GitHub settings (branch protection / allowed merge methods). Automerge fails closed if GitHub rejects the method.
2. In root `apm.yml`, under `workflows.automerge.policy`, set rules such as:

```yaml
policy:
  merge-method:
    default: squash
    rules:
      - when:
          base-branch: "^staging$"
          head-branch: "^sync/main-into-staging"
        method: merge
```

You can also match on `trigger-labels`, `authors`, or a `title` regex. Rules are first-match; everything else stays on `default` (squash).

## Related

- [Automerge dependency PRs](automerge-dependency-prs.md) — Dependabot-style bumps with parent + collection enablement
- [Automerge routing](../routing/automerge-routing.md) — events, gates, deferred merge
- [Automerge workflow](../workflows/obs-aw-automerge.md) — job-level contract
- [Choose Automerge dependency collections](automerge-services.md) — collection catalogue and full policy schema
- [Configure Automerge](configure-automerge.md) — dashboard + all `apm.yml` policy keys
- [Define local AI assets](local-ai-assets.md) — where `workflows.automerge.policy` lives
- [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md) — dashboard checkboxes
