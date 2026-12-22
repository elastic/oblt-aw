# Automerge dependency collections

## Overview

Automerge has two layers:

1. **Parent toggle:** turns Automerge on for the repository.
2. **Collection checkboxes:** choose which file collections Automerge may merge (dependency collections plus an optional catch-all).

This lets a team say: “We trust Automerge for these update types, but not for the rest.”

For Dependabot-style bumps end to end, follow [Automerge dependency PRs](automerge-dependency-prs.md). For non-dependency PRs (for example risk-labeled human or automation work), enable the **All files (non-dependency)** collection (`all-files`, off by default) and set consumer policy in `apm.yml` under `x-oblt-aw.<org>.workflows.automerge.policy`. The control plane only turns features on or off; labels, authors, forks, and optional path allow/deny rules stay in the consumer repo. For all Automerge policy knobs, see [Configure Automerge](configure-automerge.md). For the condition-based how-to, see [Automerge any PR based on conditions](automerge-any-pr.md). For detailed walkthroughs, see [Automerge user journeys](automerge-user-journeys.md).

:::{image} ../images/control-plane-dashboard-checkboxes.png
:alt: Automerge parent checkbox with nested dependency collection checkboxes on the Control Plane dashboard
:screenshot:
:::

If a dependency collection is **enabled**, matching bot PRs can continue through the normal validation, approval, and merge flow (arm while required CI is pending; deferred merge on the frequent schedule profile). If a collection is **disabled**, those PRs stay unmerged; use the Automerge link on the Control Plane dashboard or the dependency-collection gate comment to review this catalogue and enable the right collection if you want it.

Framework operators can also apply a **fleet overlay** in the same catalogue file: suspend a whole collection for every consumer, or deny a subset of PRs inside an enabled collection (for example HashiCorp Actions). Dashboard checkboxes do not override a fleet suspend or content deny. See [Fleet suspend and content deny](#fleet-suspend-and-content-deny).

```mermaid
flowchart TD
  A[Bot dependency PR] --> B{Automerge parent enabled?}
  B -->|no| Z[Skip Automerge]
  B -->|yes| C{Matching collection enabled?}
  C -->|no| Z
  C -->|yes| F{Fleet suspended?}
  F -->|yes| Z
  F -->|no| G{Content deny match?}
  G -->|yes| Z
  G -->|no| D[Validate / approve / arm]
  D --> E[Deferred merge when checks green]
```

Technical details for eligibility, validation, approval, tokens, and merge behavior live in:

- [Automerge deferred (schedule)](../workflows/obs-aw-automerge-deferred.md)
- [Automerge routing](../routing/automerge-routing.md)
- [Automerge workflow](../workflows/obs-aw-automerge.md)

## What each dependency collection means

| Collection | What it covers | Representative files | Why enable it |
|------------|----------------|----------------------|---------------|
| All files (non-dependency) | Any changed paths when consumer automerge policy allows (optional `paths.allow` / `paths.deny`) | `**/*` | Opt-in catch-all for risk-labeled or otherwise policy-gated PRs outside dependency bots; prefer a specific collection when both match |
| APM CLI version | APM CLI pin updates for agent package install | `.apm.version`, `**/.apm.version`, `.apm-cli-pin/requirements.txt` | Keep the framework APM CLI pin current when Dependabot bumps `apm-cli` |
| oblt-cli version | oblt-cli pin updates | `.oblt-cli-version`, `**/.oblt-cli-version`, `.default-oblt-cli-version`, `**/.default-oblt-cli-version` | Useful when Updatecli (or similar) bumps only the oblt-cli version pin and you already trust that automation |
| GitHub Actions bumps | Version updates for GitHub Actions and composite actions | `.github/workflows/**`, `.github/actions/**`, `**/action.yml`, `**/action.yaml` | Keep CI actions current without hand-merging routine bumps |
| pre-commit hook updates | Dependency updates for pre-commit hooks | `.pre-commit-config.yaml` | Keep local and CI hook versions moving with low review overhead |
| Python dependencies | Python package and lockfile updates | `**/pyproject.toml`, `**/requirements.txt`, `**/requirements-*.txt`, `**/poetry.lock`, `**/Pipfile`, `**/Pipfile.lock` | Useful when Python bumps are routine and low risk for your repo |
| Go dependencies | Go module and sum updates | `go.mod`, `go.sum`, `**/go.mod`, `**/go.sum` | Good for teams that accept standard Go dependency refreshes automatically |
| Update beats | elastic-agent update-beats bumps | `NOTICE.txt`, `NOTICE-fips.txt`, `go.mod`, `go.sum`, `beats` | Helpful when update-beats changes are expected and well understood |
| Node dependencies | npm/yarn/pnpm manifest, lockfile, and JS bundled dist updates | `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `dist/**/*.cjs`, `dist/**/*.js`, `dist/**/*.js.map`, `dist/**/*.mjs`, `dist/licenses.txt`, `**/package.json`, `**/package-lock.json`, `**/yarn.lock`, `**/pnpm-lock.yaml`, `**/dist/**/*.cjs`, `**/dist/**/*.js`, `**/dist/**/*.js.map`, `**/dist/**/*.mjs`, `**/dist/licenses.txt` | Keep JavaScript dependency maintenance routine and predictable (including GitHub Actions that rebuild JS under `dist/`; not generic Go/goreleaser `dist/` trees) |
| Gradle dependencies | Gradle build, version catalog, and wrapper updates | `**/build.gradle`, `**/build.gradle.kts`, `**/gradle/*.versions.toml`, `**/gradle/wrapper/gradle-wrapper.properties`, `**/gradle/wrapper/gradle-wrapper.jar`, `**/gradlew`, `**/gradlew.bat` | Keep Gradle dependency and wrapper updates routine, including nested Android builds |
| Swift Package Manager dependencies | Swift package manifest, resolved dependency, and Xcode project updates | `Package.swift`, `Package.resolved` (and `**/` variants), `**/*.xcodeproj/project.pbxproj` | Keep Swift package dependencies current in root and nested packages and Xcode projects |
| CocoaPods dependencies | CocoaPods podspec, Podfile, and lockfile updates | `*.podspec`, `Podfile`, `Podfile.lock` (and `**/` variants) | Keep native iOS dependencies current without enabling other ecosystems |
| Terraform / OpenTofu | Terraform, OpenTofu, and Terragrunt dependency updates | `**/*.tf`, `**/*.tfvars`, `**/*.tfvars.json`, `**/.terraform.lock.hcl`, `**/terragrunt.hcl`, `**/.opentofu-version`, `**/.terraform-version`, `**/.terragrunt-version` | Useful for infrastructure repos that want safe, routine IaC refreshes merged automatically |
| Open Policy Agent | Rego policies plus OPA version and configuration updates | `**/*.rego`, `**/.opa-version`, `**/opa.yaml`, `**/opa.yml` | Keep policy code and OPA tooling current while preserving review control elsewhere |
| Updatecli compose / version | Updatecli compose policy catalog and tool version pin updates | `updatecli-compose.yaml`, `updatecli-compose.yml`, `**/updatecli-compose.yaml`, `**/updatecli-compose.yml`, `.updatecli-version`, `**/.updatecli-version` | Useful when Updatecli itself bumps policy image pins or its own tool version and you already trust those catalogs |
| VM / container images | CI runner, Docker/container, Compose, and snapshot-environment image-pin updates | `.buildkite/**`, `**/Dockerfile`, `**/Dockerfile.*`, `**/docker-compose.yml`, `**/docker-compose.yaml`, `testing/environments/snapshot.yml` | Handy when image-pin bumps are expected and you trust the matching automation path |
| Package version | `.package-version` bump automation | `.package-version`, `**/.package-version` | Useful for repos that treat version file bumps as routine automation |

When `vm-images` or `github-actions` covers every changed file, it takes precedence over `gradle`, `swiftpm`, and `cocoapods`. For example, `.buildkite/build.gradle` stays in `vm-images`, and `.github/actions/sdk/Package.swift` stays in `github-actions`. The infrastructure collection must be enabled; enabling only the mobile collection does not override it.

Collection ids and globs are defined in [`config/obs/automerge-dependency-collections.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/automerge-dependency-collections.json). Example entry:

```json
{
  "id": "github-actions",
  "description": "GitHub Actions and composite action version bumps",
  "file-glob": [
    ".github/workflows/**",
    ".github/actions/**",
    "**/action.yml",
    "**/action.yaml"
  ]
}
```

On the Control Plane dashboard, that collection appears as an indented checkbox under Automerge (`obs:automerge:github-actions`).

## Fleet suspend and content deny [fleet-suspend-and-content-deny]

Use these fields in [`config/obs/automerge-dependency-collections.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/automerge-dependency-collections.json) when you need a fleet-wide hold without editing every Control Plane dashboard.

**Suspend a collection** — set on that collection entry:

```json
{
  "id": "terraform",
  "description": "Terraform/OpenTofu/Terragrunt dependency and lockfile updates",
  "file-glob": ["**/*.tf"],
  "suspended": true,
  "suspend-reason": "HCSEC-2026-64 temporary hold"
}
```

While `suspended` is true, Automerge blocks that collection for every consumer even when the dashboard checkbox is on. The gate comment names the fleet suspend and reason (it does not tell people to enable the checkbox).

**Deny a subset inside a collection** — add optional `content-deny-rules` on that collection entry. Phase 1 matching is `match.action-ref` globs (`*` / `**`, same as collection `file-glob`) against remote `uses:` action refs in the PR diff (for example `hashicorp/*`). Local `./` and `docker://` refs are ignored. Optional `until` is documentary only; remove or empty the rule when the hold ends.

```json
{
  "id": "github-actions",
  "description": "GitHub Actions and composite action version bumps",
  "file-glob": [
    ".github/workflows/**",
    ".github/actions/**",
    "**/action.yml",
    "**/action.yaml"
  ],
  "content-deny-rules": [
    {
      "id": "hcsec-2026-64-hashicorp-actions",
      "match": {
        "action-ref": ["hashicorp/*"]
      },
      "reason": "HCSEC-2026-64 temporary hold",
      "until": "2026-12-31"
    }
  ]
}
```

Effective allow rule:

```text
allow = dashboard-enabled ∩ not fleet-suspended ∩ not content-denied
```

Invalid overlay config (bad types, suspended without `suspend-reason`, empty `action-ref`, top-level `content-deny-rules`) fails closed. Omit the overlay fields (or clear them) to restore dashboard-only behavior. Content deny fails closed when a rule applies and GitHub omits a usable patch for a changed file (binary, truncated, or too large).

## Consumer policy (`apm.yml`) [consumer-policy-apmyml]

How-to entry point for dashboard enablement plus every policy key: [Configure Automerge](configure-automerge.md).

Optional under `x-oblt-aw.<org>.workflows.automerge.policy`:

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

- **Trigger labels:** `oblt-aw/ai/merge-ready` is always effective. Listed labels are added; omitting merge-ready does not remove it. Who applies the label ([Dependency Review](dependency-review.md), a repository classifier / bridge, or a maintainer) must be an allowed label actor.
- **Label actors:** Always enforced. Default trust is Vault only (`elastic-vault-github-plugin-prod[bot]`). Automerge reads the PR timeline and treats a trigger label as absent unless the latest `labeled` event was applied by an allowed actor. List exact REST actor logins under `label-actors.allow` (include `[bot]` for GitHub Apps; bare app slugs do not match) to opt in humans, `github-actions[bot]` (for example fork / classifier fallbacks), or other bots. Vault is always included. If the timeline cannot be read, verify and live merge fail closed.
- **Authors:** Control-plane bots in [`allowed_pr_authors.json`](https://github.com/elastic/oblt-aw/blob/main/config/obs/allowed_pr_authors.json) are always allowed. `allow-list` adds logins; `author-association` allows non-bot authors whose GitHub `author_association` matches. For `MEMBER`, the consumer TokenPolicy must include `members: read` so verify can resolve private org membership (otherwise private members often appear as `CONTRIBUTOR` — see [Automerge rejects MEMBER as CONTRIBUTOR](../troubleshooting/common-problems/automerge-author-association-contributor.md)).
- **Forks:** Default `disabled` keeps same-repo only. `author-association` soft-allows the fork gate when association matches (for example Elastic employee forks with `MEMBER` / `OWNER`). The PR path still cannot approve or merge forks (no OIDC for Vault). End-to-end MEMBER fork completion uses the frequent schedule lane; same-repo branches remain the supported human path for immediate approve/merge. Both `authors` and `forks` gates must pass.
- **Allowed days of week:** Optional list of lowercase English weekday names (`monday` … `sunday`). Evaluated in **UTC** at merge time (and again on the deferred path). Omitted or empty means every day. Unknown names or a non-list value fail policy resolve closed. On a blocked day, Automerge can still approve and arm the PR; merge waits until an allowed UTC day.
- **Wait for enabled auto-merge:** Optional boolean (`wait-for-enabled-automerge`). When `true`, merge waits until GitHub **Enable auto-merge** is on for that PR (UI or `gh pr merge --auto`). Automerge can still approve and arm while it is off. Unreadable `auto_merge` state fails closed. After it is on, Automerge still merges over REST. Enabling that button also arms GitHub’s own merger, which may merge under branch rules even while a framework-only gate (for example weekday or required logins) is still soft-deferring. Default `false`. Non-boolean values fail policy resolve closed.
- **Paths (all-files only):** Optional `paths.allow` and `paths.deny` globs. When `all-files` is the matched collection, every changed file (and any rename `previous_filename`) must match `allow` (if set) and none may match `deny` (`deny` wins). Globs support only `*` and `**` (same as collection `file-glob`); `?` and character classes are rejected. Omitted or empty lists leave path scope unrestricted. An invalid `paths` block (unknown keys, blank entries, unsupported syntax) fails closed. Specific dependency collections ignore this block.
- **Merge method:** Optional. REST merge uses `squash` unless you set `merge-method`. `default` is `squash`, `merge`, or `rebase`. `rules` are evaluated in order; the first match wins. Each rule needs `method` and a non-empty `when` with one or more of `base-branch` / `head-branch` / `title` (JavaScript RegExp-compatible regex), `trigger-labels`, or `authors` (exact logins). Use `^` / `$` for anchors — Python-only forms such as `\A` / `\Z` are rejected so normalize and runtime matching agree. Listed matchers in a rule are AND; within `authors` or `trigger-labels`, any entry matches. Unmatched PRs keep `default`. Invalid config fails policy resolve closed. The merge path re-resolves the method from live PR fields immediately before the REST call (so a matching label added during approve still applies on an unchanged head). If GitHub rejects the chosen method (branch protection / allowed merge methods), Automerge fails closed and does not try another method.
- **Required approvals:** Optional. `required-approvals.logins` lists exact review `user.login` values that must have latest decisive `APPROVED` on the live head **in addition to** the normal non-author approval. Missing logins soft-defer (arm / frequent schedule retry). `CHANGES_REQUESTED` or `DISMISSED` from a listed login fails closed. `required-approvals.codeowners.require: true` makes Automerge skip Vault bypass so classic CODEOWNERS / required reviews apply via `GITHUB_TOKEN`. Optional `codeowners.paths` globs (`*` / `**` only) limit that to matching changed files; empty or omitted paths with `require: true` means every file on the PR. Omitted `codeowners` or `require: false` keeps today’s Vault behavior. Invalid shapes fail policy resolve closed. Related: [#2593](https://github.com/elastic/oblt-aw/issues/2593), [#2639](https://github.com/elastic/oblt-aw/issues/2639).
- **Defaults when `policy` is omitted:** merge-ready only, label actors Vault-only, forks disabled, authors allow-list with no extras (today’s bot path), no path restriction, all UTC weekdays allowed, wait-for-enabled-automerge off, squash merge, no required external approvals.
- **CODEOWNERS / merge queue:** Automerge merges over REST as the Vault app when `shared-token-policy` is set **and** `required-approvals.codeowners.require` is not in force for the PR, using the resolved merge method. It does not enqueue into a merge queue.

See also [Configure Automerge](configure-automerge.md), [Automerge any PR based on conditions](automerge-any-pr.md), [Automerge dependency PRs](automerge-dependency-prs.md), [Automerge user journeys](automerge-user-journeys.md), [Local AI assets](local-ai-assets.md), and [Automerge routing](../routing/automerge-routing.md).

## Choosing what to enable

- Start with the **parent Automerge toggle**.
- Enable only the collections that match your repository.
- Leave **All files (non-dependency)** disabled until you have consumer policy and a trusted label path. How-to: [Automerge any PR based on conditions](automerge-any-pr.md). Walkthroughs: [Automerge user journeys](automerge-user-journeys.md).
- If you are unsure, leave a collection disabled until you are comfortable with the risk.
