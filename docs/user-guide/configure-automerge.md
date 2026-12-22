# Configure the Automerge agentic workflow

## Overview

Automerge configuration has two layers:

1. **Control Plane dashboard** — turn Automerge on and choose which file collections may merge.
2. **Consumer policy in root `apm.yml`** — optional rules for trigger labels, who may apply those labels, authors, forks, UTC weekdays, wait-for-enabled-automerge, and (for `all-files` only) path allow/deny.

The **control plane** only enables and gates. The **framework** owns approve, merge, deferred retry, and how policy is enforced. You do not need `apm.yml` for routine Dependabot-style collections with the default merge-ready label path.

Collection catalogue (what each checkbox covers): [Choose Automerge dependency collections](automerge-services.md). Condition-based how-to: [Automerge any PR based on conditions](automerge-any-pr.md). Step-by-step journeys: [Automerge user journeys](automerge-user-journeys.md).

```mermaid
flowchart TD
  A[Enable obs:automerge + collections on dashboard] --> B[Optional: apm.yml automerge.policy]
  B --> C[Matching PR event]
  C --> D{Parent and collection pass?}
  D -->|no| Z[Skip Automerge]
  D -->|yes| E{Policy gates pass?}
  E -->|no| Z
  E -->|yes| F[Approve / squash-merge or arm]
```

## Prerequisites

- The repository is onboarded and Automerge client triggers are installed ([Onboard a repository](onboard-a-repository.md)).
- You can open the Control Plane dashboard issue (`label:oblt-aw/dashboard`) ([Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md)).
- For `apm.yml` policy, you know your org key (for example `obs`) under `x-oblt-aw.<org>` ([Define local AI assets](local-ai-assets.md)).

## Who owns what

| Concern | Owner |
|---------|--------|
| Parent Automerge and collection checkboxes | You via Control Plane dashboard |
| Optional `apm.yml` automerge policy | You in the consumer repository (PR **base** ref) |
| Applying an effective trigger label | Maintainer, [Dependency Review](dependency-review.md), or [PR Risk Classifier](pr-risk-classifier.md) |
| Approve, merge, and deferred retry | Framework Automerge route |

## Enable Automerge on the Control Plane dashboard

1. Open the Control Plane dashboard issue.
2. Check **Automerge** (`obs:automerge`).
3. Check only the collections you trust (for example `obs:automerge:github-actions`). Leave **All files (non-dependency)** (`obs:automerge:all-files`) off until you have a trigger-label path and any custom policy you need.
4. Wait for the next matching PR event. Checkbox edits do not start Automerge by themselves.

Meanings and representative paths: [Choose Automerge dependency collections](automerge-services.md). Checkbox mechanics: [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md).

## Consumer policy (`apm.yml`)

Optional under `x-oblt-aw.<org>.workflows.automerge.policy` in root `apm.yml` on the branch Automerge reads as the PR **base** (usually the default branch).

Canonical schema notes also live in [Choose Automerge dependency collections](automerge-services.md#consumer-policy-apmyml).

### Full example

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
          label-actors:
            allow:
              - nightshift-bot[bot]   # humans OK during beta; vault bot always added
          forks:
            mode: author-association   # or: disabled (default)
            author-associations:
              - MEMBER
              - OWNER
          authors:
            mode: author-association   # or: allow-list (default)
            allow-list: []             # used when mode is allow-list
            author-associations:
              - MEMBER
              - OWNER
          allowed-days-of-week:        # optional; omit or [] = all UTC days
            - monday
            - tuesday
            - wednesday
            - thursday
          wait-for-enabled-automerge: true  # optional; default false
          paths:                       # optional; only applies to all-files
            allow:
              - docs/**
            deny:
              - "**/*.go"
              - helm/**
          merge-method:                # optional; default squash
            default: squash
            rules:
              - when:
                  base-branch: "^staging$"
                  head-branch: "^sync/main-into-staging"
                method: merge
          required-approvals:          # optional; merge-time external gates
            logins:
              - copilot-pull-request-reviewer[bot]  # example; verify the real review login
            codeowners:
              require: true
              paths:                   # empty / omitted with require true = all files
                - "**/*.go"
                - helm/**
```

### Policy keys

| Key | Default when `policy` is omitted | What it does |
|-----|----------------------------------|--------------|
| `trigger-labels` | `oblt-aw/ai/merge-ready` only | Extra labels that make a PR eligible. Listed labels are **added**; omitting merge-ready does **not** remove it. |
| `label-actors` | Vault only (`elastic-vault-github-plugin-prod[bot]`) | Latest `labeled` timeline event for a trigger label must come from an allowed actor. Exact REST logins (include `[bot]` for Apps). Vault is always included; list humans, `github-actions[bot]`, or other bots under `allow` to opt in. Unreadable timeline fails closed. |
| `authors` | `allow-list` with no extras | Control-plane bots in [`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) always pass. `allow-list` adds logins; `author-association` allows non-bot authors whose GitHub `author_association` matches. |
| `forks` | `disabled` (same-repo only) | `author-association` soft-allows the fork gate when association matches (for example `MEMBER` / `OWNER`). Fork `pull_request` cannot mint Vault OIDC, so the PR path does not approve/merge forks; the frequent schedule completes policy-eligible MEMBER forks ([#2716](https://github.com/elastic/oblt-aw/issues/2716), [#2728](https://github.com/elastic/oblt-aw/issues/2728)). Same-repo branches stay the supported path for immediate approve/merge. |
| `allowed-days-of-week` | All UTC days | Lowercase English weekday names. Evaluated in **UTC** at merge time (and again on the deferred path). On a blocked day, Automerge can still approve and arm; merge waits for an allowed UTC day. Unknown names fail resolve closed. |
| `wait-for-enabled-automerge` | `false` | When `true`, merge waits until GitHub **Enable auto-merge** is on for that PR (UI or `gh pr merge --auto`). Automerge can still approve and arm while it is off. Unreadable `auto_merge` state fails closed. After it is on, the framework still merges over REST. Turning on Enable auto-merge also arms GitHub’s own merger, which may merge when branch rules pass even if a framework-only gate (for example `allowed-days-of-week` or `required-approvals.logins`) is still soft-deferring. Non-boolean values fail resolve closed. |
| `paths` | Unrestricted | `allow` / `deny` globs for the **`all-files`** collection only (`deny` wins). Supports `*` and `**` only. Specific dependency collections ignore this block. Invalid `paths` fails closed. |
| `merge-method` | `squash` (default method) | Optional REST merge method selection. `default` can be `squash`, `merge`, or `rebase`. Ordered rules choose a method from PR fields (first match wins); unmatched PRs use `default`. Invalid config or GitHub rejecting the resolved method fails closed (no fallback). |
| `required-approvals` | Off (no extra external gates) | Optional merge-time external approvals. `logins` requires latest decisive `APPROVED` reviews from exact `user.login` values (missing approvals soft-defer; `CHANGES_REQUESTED` / `DISMISSED` fails closed). `codeowners.require: true` skips Vault bypass so classic CODEOWNERS / required reviews apply; optional `codeowners.paths` globs scope that requirement. |

### Defaults when you omit `policy`

- Trigger label: `oblt-aw/ai/merge-ready` only
- Label actors: Vault only (`elastic-vault-github-plugin-prod[bot]`)
- Forks disabled
- Authors: allow-list with control-plane bots and no consumer extras
- No path restriction
- All UTC weekdays allowed
- Wait-for-enabled-automerge off
- Merge method: squash
- No required external approvals

### Per-PR hold with Enable auto-merge

When `wait-for-enabled-automerge: true` is set for the repo:

1. **Hold** — leave GitHub auto-merge off on the PR (default for new PRs). Automerge may still approve and arm; merge waits.
2. **Allow merge** — turn on **Enable auto-merge** in the PR UI, or run `gh pr merge --auto` (choose the same merge method your policy uses). Automerge then merges over REST on the next eligible path (PR event or frequent schedule).
3. **Scripts / agents** — keep auto-merge disabled while testing (for example a `--disable-automerge` flag that never enables it). Clear the hold the same way a human would: enable auto-merge when ready.

**Native GitHub merger:** Enable auto-merge is the intentional allow signal, and the framework still intends to merge over REST when the trigger label and Automerge gates pass. The same button also lets GitHub merge on its own when repository branch rules are satisfied. If you also use merge-only framework gates such as `allowed-days-of-week` or `required-approvals.logins`, GitHub may merge while those gates are still waiting. Prefer not to combine those gates with this hold unless that race is acceptable.

### CODEOWNERS / merge queue

Automerge merges over REST as the Vault app when `shared-token-policy` is set **and** `required-approvals.codeowners.require` is not in force for the PR, using the resolved merge method. It does not enqueue into a merge queue.

## Optional local AI assets

For repo-specific agent instructions or model overrides on Automerge's approve agent, use [Define local AI assets](local-ai-assets.md). Consumer `setup-commands` are not forwarded to the approve agent because it only needs PR metadata. Policy keys above are separate from `inputs`.

## Check that policy applied

1. Open a PR that should exercise Automerge (or label / synchronize an existing one).
2. Confirm approve/merge or arm when gates should pass; confirm skip when a gate should fail ([Automerge user journeys — fail-closed](automerge-user-journeys.md#journey-6-fail-closed-intentional-skip)).
3. For resolve failures (invalid policy), inspect the Automerge Actions run and the resolve / verify job logs.

## Related

- [Automerge any PR based on conditions](automerge-any-pr.md) — condition-based how-to
- [Automerge routing](../routing/automerge-routing.md) — events and runtime gates
- [Automerge user journeys](automerge-user-journeys.md) — enable `all-files` and prove gates
- [Choose Automerge dependency collections](automerge-services.md) — collection catalogue and schema anchor
- [Configure Dependency Review](configure-dependency-review.md) — merge-ready risk ceiling that can feed Automerge
- [Define local AI assets](local-ai-assets.md) — `apm.yml` structure and resolve
- [Opt in or opt out of Automerge dependency collections](opt-in-opt-out.md) — dashboard checkboxes
