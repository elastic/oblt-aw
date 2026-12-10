---
navigation_title: Automerge rejects MEMBER as CONTRIBUTOR
description: Private org members show as CONTRIBUTOR in verify until the Vault TokenPolicy grants members:read.
applies_to: {}
---

# Automerge rejects MEMBER as CONTRIBUTOR

## Symptom

`automerge / verify` succeeds as a job but sets `proceed=false`. Logs look like:

```text
PR #<n>: author '<login>' association='CONTRIBUTOR' is not allowed by automerge policy
```

The same author is an Elastic org member (and may show as `MEMBER` in the GitHub UI or with a personal token). Approve and merge jobs stay skipped. Consumer `apm.yml` uses `authors.mode: author-association` with `MEMBER` / `OWNER`.

## Cause

`GITHUB_TOKEN` cannot read private organization membership, so REST `author_association` often stays `CONTRIBUTOR` for org members who hide membership. Verify mints a Vault token when `shared-token-policy` is set **and** the PR is same-repo, then checks membership with `GET /orgs/{org}/members/{user}` when policy allows `MEMBER`. Fork `pull_request` workflows do not get OIDC (`id-token`), so verify skips Vault mint there and sets `proceed=false` even when association already matches (keeps the check green without approve/merge). The frequent schedule lane mints Vault with OIDC and can complete policy-eligible MEMBER forks after re-validation ([#2728](https://github.com/elastic/oblt-aw/issues/2728)). Verified membership is extra evidence for author/fork gates (the reported association stays unchanged) and is forwarded into approve instructions so the same-repo approve identity can stay on `GITHUB_TOKEN`. That check needs `members: read` on the consumer TokenPolicy in `elastic/catalog-info`. Without it, the membership check is denied and verify has no MEMBER evidence.

## Fix

1. Confirm the consumer workflow TokenPolicy includes `members: read` under `permissionset.additional_permissions` (and the `permission-members-read` tag). Example pattern: [token-policy-oblt-infra-team-membership](https://github.com/elastic/catalog-info/blob/main/resources/github-token-policies/token-policy-oblt-infra-team-membership.yaml).
2. Merge the catalog change and wait for Vault to realize the policy.
3. Re-run Automerge (re-apply the trigger label or push) and check verify logs for `verified org membership`.

See also [obs-aw-automerge](../../workflows/obs-aw-automerge.md) (`verify` job) and [Use GitHub ephemeral tokens](../../admin-guide/use-gh-ephemeral-tokens.md).
