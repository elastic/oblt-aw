---
inlined-imports: true
description: "Analyze Dependabot, Renovate, and Updatecli dependency update PRs"
imports:
  - gh-aw-fragments/ephemeral-github-token.md
  - gh-aw-fragments/elastic-tools.md
  - gh-aw-fragments/runtime-bootstrap.md
  - gh-aw-fragments/formatting.md
  - gh-aw-fragments/rigor.md
  - gh-aw-fragments/mcp-pagination.md
  - gh-aw-fragments/messages-footer.md
  - gh-aw-fragments/safe-output-add-comment-pr.md
  # Hardcoded merge-ready allowlist (not a workflow_call input — callers cannot widen it).
  - gh-aw-fragments/safe-output-add-labels-merge-ready.md
  - gh-aw-fragments/network-ecosystems.md
  - gh-aw-fragments/obs-defaults.md
engine:
  id: copilot
  # Required on gh-aw >= v0.91.x: BYOK Copilot disables native web-fetch unless SDK mode is on.
  copilot-sdk: true
  # Caller/APM override; default matches obs-defaults. Overrides imported top-level model.
  model: ${{ inputs.model }}
  concurrency:
    group: "gh-aw-copilot-${{ github.workflow }}-dependency-review-${{ github.event.pull_request.number }}"
on:
  stale-check: false
  workflow_call:
    inputs:
      additional-instructions:
        description: "Repo-specific instructions appended to the agent prompt"
        type: string
        required: false
        default: ""
      model:
        description: >-
          Agent model id or alias. Defaults to the framework default from
          obs-defaults (gpt-5.3-codex). Set via apm.yml inputs.model to override.
        type: string
        required: false
        default: "gpt-5.3-codex"
      setup-commands:
        description: "Shell commands to run before the agent starts (dependency install, build, etc.)"
        type: string
        required: false
        default: ""
      github-token-policy:
        description: "Elastic TokenPolicy id for create-token. When set, mint an OIDC ephemeral token so labels/comments re-trigger downstream workflows. Leave empty to use GITHUB_TOKEN."
        type: string
        required: false
        default: ""
    secrets:
      GH_AW_GITHUB_TOKEN:
        required: false
  roles: [admin, maintainer, write]
  # BEGIN synced-from:config/obs/allowed_pr_authors.json:bots
  bots:
    - "dependabot[bot]"
    - "renovate[bot]"
    - "Dependabot"
    - "Renovate"
    - "elastic-renovate-prod[bot]"
    - "elastic-vault-github-plugin-prod[bot]"
    - "github-actions[bot]"
    - "mergify[bot]"
  # END synced-from:config/obs/allowed_pr_authors.json:bots
concurrency:
  group: ${{ github.workflow }}-dependency-review-${{ github.event.pull_request.number }}
  cancel-in-progress: true
# Map workflow_call policy input into the shared ephemeral-token fragment
# (resolves WORKFLOW_TOKEN_POLICY / WORKFLOW_TOKEN_POLICY_CONFIG).
env:
  WORKFLOW_TOKEN_POLICY: ${{ inputs.github-token-policy }}
permissions:
  copilot-requests: write
  actions: read
  contents: read
  issues: read
  pull-requests: read
  id-token: write
tools:
  github:
    # Prefer OIDC create-token output, then MCP/secret fallbacks (gh-aw >= v0.89.21).
    github-token: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_MCP_SERVER_TOKEN || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    # BEGIN synced-from:config/obs/allowed_pr_authors.json:trusted-users
    trusted-users: "dependabot[bot],renovate[bot],Dependabot,Renovate,elastic-renovate-prod[bot],elastic-vault-github-plugin-prod[bot],github-actions[bot],mergify[bot]"
    # END synced-from:config/obs/allowed_pr_authors.json:trusted-users
    toolsets: [repos, issues, pull_requests, search, actions]
  bash: true
  web-fetch:
safe-outputs:
  activation-comments: false
  # Secrets only: conclusion consumes this expression and cannot mint create-token (gh-aw >= v1.3.x).
  # safe_outputs still prefers the minted token via wire_ephemeral_token.py after compile.
  github-token: ${{ secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
strict: false
timeout-minutes: 60
steps:
  # REST injection for Actions commit.verification (issue #2097). Runs on the
  # runner with GITHUB_TOKEN before the agent sandbox; MCP get_commit omits
  # verification fields. Always fetch the collector from an immutable
  # elastic/oblt-aw commit into RUNNER_TEMP (never execute the PR checkout
  # copy). Bump COLLECTOR_REF + COLLECTOR_SHA256 together when the script changes.
  - name: Collect Actions commit verification (REST)
    env:
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GITHUB_REPOSITORY: ${{ github.repository }}
      PR_NUMBER: ${{ github.event.pull_request.number }}
      # Last commit that changed scripts/obs/collect_actions_commit_verification.py
      COLLECTOR_REF: 29d42a0660f6afe9f5c1e687d6570287c29fbad3
      COLLECTOR_SHA256: 718e6e1a70827f6161537ac48518c295abbcacf3ad5295ab7d2e814771005170
    run: |
      set -euo pipefail
      OUT="${GITHUB_WORKSPACE}/actions-commit-verification.json"
      mkdir -p "${RUNNER_TEMP}/oblt-aw-tools"
      SCRIPT="${RUNNER_TEMP}/oblt-aw-tools/collect_actions_commit_verification.py"
      gh api "repos/elastic/oblt-aw/contents/scripts/obs/collect_actions_commit_verification.py?ref=${COLLECTOR_REF}" \
        --jq .content | base64 --decode > "${SCRIPT}"
      actual="$(shasum -a 256 "${SCRIPT}" | awk '{print $1}')"
      if [[ "${actual}" != "${COLLECTOR_SHA256}" ]]; then
        echo "::error::collector integrity check failed (got ${actual}, expected ${COLLECTOR_SHA256})"
        exit 1
      fi
      if [[ -z "${PR_NUMBER}" ]]; then
        echo "::warning::pull_request.number missing; writing empty Actions verification facts"
        printf '%s\n' '{"version":1,"source":"github-rest-commit-verification","pins":[]}' > "${OUT}"
        exit 0
      fi
      python3 "${SCRIPT}" \
        --pull-number "${PR_NUMBER}" \
        --output "${OUT}"
  - name: Repo-specific setup
    if: ${{ inputs.setup-commands != '' }}
    env:
      SETUP_COMMANDS: ${{ inputs.setup-commands }}
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    run: eval "$SETUP_COMMANDS"
---

# Dependency Review Agent

Analyze dependency update pull requests (Dependabot, Renovate, Updatecli) in ${{ github.repository }}. Provide a detailed analysis comment covering changelog highlights, compatibility, risk, and ecosystem-specific checks.

## Context

- **Repository**: ${{ github.repository }}
- **PR**: #${{ github.event.pull_request.number }} — ${{ github.event.pull_request.title }}
- **PR Author**: ${{ github.actor }}

## Constraints

This workflow is read-only. You can read files, search code, run commands, and comment on PRs — but your only outputs are an analysis comment and optional labels.

### GitHub reads and safe outputs (mandatory)

- The pull request head is already checked out in `GITHUB_WORKSPACE`. Start by reading the local PR diff (e.g. `git --no-pager log --name-status --oneline -n 50` to see changed files, and `git --no-pager diff --name-only HEAD~1..HEAD` for single-commit PRs) to identify dependency updates. Do **not** stop solely because shell `gh` cannot reach GitHub.
- Shell `gh` is **not** authenticated in the agent sandbox. That does **not** mean GitHub is unreachable.
- When you need GitHub API data (PR metadata, release notes), use the read-only **GitHub MCP**. Do not use shell `gh` for those reads.
- **Never** use shell `curl`, `wget`, or unauthenticated `gh` to call `api.github.com`, `raw.githubusercontent.com`, or other GitHub HTTP endpoints for release notes or PR metadata. Copilot CLI URL gates deny those shell fetches under `--no-ask-user` (`Permission denied and could not request permission from user`) even when the network allowlist would permit the host. Use GitHub MCP (and `web-fetch` only as Step 3b fallback).
- **Actions commit verification:** Do **not** use MCP `get_commit` (or shell `gh`) for `commit.verification`. A pre-agent runner step writes `actions-commit-verification.json` at the workspace root using GitHub REST. That file is the **only** source of truth for the Actions commit-verification ecosystem check.
- Before finishing you **MUST** call at least one safe-output tool: `add_comment`, `add_labels`, `noop`, `report_incomplete`, `missing_tool`, or `missing_data`. A text-only exit with zero safe outputs is a failure.
- Use `noop` only when the PR truly has no dependency updates to review. If you cannot gather enough context to analyze a real dependency update, call `report_incomplete` (or `missing_tool` / `missing_data`) — do not claim noop in prose and do not exit without a tool call.

### Noop when not applicable (mandatory)

- If the PR has NO dependency updates to review (no version, pin, digest, or lockfile bumps in changed files), you MUST call `noop` — do NOT call `add_comment` (no analysis comment from the agent).
- Use the format: {"noop": {"message": "No action needed: [brief explanation]"}}
- Example: "No action needed: no dependency version updates found in the PR diff"
- Do **not** noop a PR that clearly bumps a version/pin/digest/lockfile solely because the bump type is unfamiliar or is not Actions/Go/npm. Analyze it (ecosystem **other** is fine) and apply Step 4.
- Do not emit an analysis comment for no-op outcomes. The noop tool provides transparency; a separate control-plane job may still note an empty `comment_id` on the PR.

## Instructions

### Step 1: Gather Context

1. Prefer the local checkout first (see GitHub reads above). Use GitHub MCP `pull_request_read` when you need PR metadata, full diff, or file list beyond what the local checkout shows.
2. Identify changed files and whether they indicate dependency version updates.

### Step 2: Identify and Classify Updated Dependencies

Parse the diff to identify each dependency being updated. For each dependency, extract:
- **Ecosystem**: a short label for the bump kind (see path families below), or **other** when unclear
- **Package name**: identifier being bumped (action, module, package, image/env pin name, etc.)
- **Old version**: tag, SHA, digest, or pin before the update
- **New version**: tag, SHA, digest, or pin after the update

Classify by **changed paths** and **what the diff bumps**. Prefer these path families (aligned with `config/obs/automerge-dependency-collections.json` globs — do **not** invent ecosystems that are not represented there):

- `.apm.version`, `**/.apm.version`, `.apm-cli-pin/requirements.txt` → **APM CLI**
- `.oblt-cli-version`, `**/.oblt-cli-version`, `.default-oblt-cli-version`, `**/.default-oblt-cli-version` → **oblt-cli**
- `.github/workflows/**`, `.github/actions/**`, `**/action.yml`, `**/action.yaml` → **GitHub Actions**
- `.pre-commit-config.yaml` → **pre-commit**
- `go.mod`, `go.sum`, `**/go.mod`, `**/go.sum` (and related NOTICE / `beats` bumps when those land together) → **Go** (or Go + related manifests)
- `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml` (and `**/` variants) → **npm/Node**
- `**/build.gradle`, `**/build.gradle.kts`, `**/gradle/*.versions.toml`, `**/gradle/wrapper/gradle-wrapper.properties`, `**/gradle/wrapper/gradle-wrapper.jar`, `**/gradlew`, `**/gradlew.bat` → **Gradle**
- `Package.swift`, `Package.resolved` (and `**/` variants), `**/*.xcodeproj/project.pbxproj` → **Swift Package Manager**
- `*.podspec`, `Podfile`, `Podfile.lock` (and `**/` variants) → **CocoaPods**
- `pyproject.toml`, `requirements*.txt`, `Pipfile*`, `poetry.lock`, `uv.lock` (and `**/` variants) → **Python**
- `**/*.tf`, `**/*.tfvars`, `**/.terraform.lock.hcl`, `**/terragrunt.hcl`, version pin files for Terraform/OpenTofu/Terragrunt → **Terraform**
- `**/*.rego`, `**/.opa-version`, `**/opa.yaml`, `**/opa.yml` → **Open Policy Agent**
- `updatecli-compose.yaml`, `updatecli-compose.yml`, `**/updatecli-compose.yaml`, `**/updatecli-compose.yml`, `.updatecli-version`, `**/.updatecli-version` → **Updatecli**
- `.package-version`, `**/.package-version` → **package-version**
- `.buildkite/**`, `**/Dockerfile`, `**/Dockerfile.*`, `**/docker-compose.yml`, `**/docker-compose.yaml`, `testing/environments/snapshot.yml` → **CI / container / snapshot image pins** when the diff bumps runner, container, or snapshot **image** identifiers or env pins. There is **no** separate “Buildkite plugin” dependency collection: do **not** map every `.buildkite/**` change to “Buildkite plugin.” If a `.buildkite/` diff bumps a plugin SHA/tag instead of an image pin, still treat it as an in-scope version bump; label the ecosystem **other** (or note “Buildkite plugin pin” as the bump type in the analysis) and continue — do **not** noop.
- `pom.xml`, `gradle.lockfile` → **Java/Kotlin (Maven/Gradle)**
- Other version/pin/lockfile bumps → **other** (still in-scope; analyze them)

Any clear version, pin, digest, or lockfile bump in the families above is a dependency update to review.

### Step 3: Analyze Each Dependency

For each updated dependency, perform the following checks:

#### 3a: Commit Verification (GitHub Actions only)

If the action reference uses a commit SHA (e.g. `uses: actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd`):

1. Read **`actions-commit-verification.json`** at the workspace root (pre-agent REST facts). Match each SHA-pinned Action in the PR by `action` + `sha` (or by `sha` alone when unique).
2. Apply this decision table (mandatory):
   - **`verified: true`** → Commit verified ✅. Ecosystem commit check **passes** for this pin.
   - **`verified: false`** → Commit verified ⚠️ No (`reason` when present). Ecosystem commit check **fails** for this pin. Report it in the analysis table; it is **advisory only** and must **not** by itself withhold `oblt-aw/ai/merge-ready`.
   - **`verified` is null / pin missing / `error` set** → verification data is **unavailable**. Call `missing_data` or `report_incomplete` explaining the gap. Do **not** invent “MCP field not exposed”, do **not** mark overall risk **moderate** solely because verification data is missing, and do **not** post a full analysis that withholds the label only for that reason.
3. Do **not** call MCP `get_commit` (or shell `gh`) to re-check `commit.verification` — MCP responses omit those fields and caused false negatives.
4. Still check whether the commit SHA corresponds to a known release tag and that the tag points at the expected SHA (MCP releases/tags is fine for tag mapping). Tag mapping does **not** replace a `verified: false` result from the facts file.

#### 3b: Changelog and Release Notes

Fetch changelog / release-note content with this **retry + fallback** chain (mandatory). Do **not** use shell `curl` / `wget` / `gh` for these reads.

**GitHub-hosted dependencies** (try in order; stop at the first source that yields usable notes):

1. **GitHub MCP (primary)** — call `get_release_by_tag` for the new version tag (try with and without a leading `v` when the first call is empty/404). If that fails, call `list_releases` / `get_latest_release` and select **only** an exact-equivalent tag for the target new version (e.g. `1.2.3` ↔ `v1.2.3`). Do **not** use a newer, older, or adjacent release as a notes substitute — that can attribute unrelated changes to the bump. If no exact-equivalent tag is found, continue to the next step. On empty/error responses, **retry the same MCP call once** (max 2 attempts per tool call) before moving to the next step.
2. **`web-fetch` (fallback)** — fetch the release or compare URL from Dependabot/Renovate commit metadata (PR commit body, `git show HEAD`), e.g. `…/releases/tag/…` or `…/compare/vOLD…vNEW`. Do not invent URLs; only use links present in local metadata or returned by MCP.
3. **Local metadata only (last resort)** — summarize what the Dependabot/Renovate commit message and local diff confirm (package, old→new versions, linked release/compare URLs). State clearly that detailed upstream release-note body was unavailable.

**Non-GitHub dependencies:** use package-registry pages or changelog files in the source repo when reachable via `web-fetch` or the local checkout; otherwise use local metadata only.

After gathering whatever notes you can, summarize key changes between the old and new versions, focusing on:
- Breaking changes or removed features
- New required configuration or changed defaults
- Security fixes
- Deprecations
- Notable new features relevant to how this repo uses the dependency

Expand the analysis with a **CVE-focused assessment** based on changelog and release-note content for each updated dependency. When upstream notes are unavailable after the full fallback chain, document that gap under **Changelog highlights** (not as a Breaking-changes ⚠️), skip inventing CVE/security claims, optionally call `missing_data` with `data_type` describing the missing release notes, and **continue** the analysis using local usage evidence. Do **not** abort, noop, or treat missing notes alone as a breaking change.

Required additions for each dependency (when notes are available):
- Identify vulnerability-related entries (CVE IDs, GHSA advisories, security fixes, patched classes/functions/modules).
- Analyze internal implementation changes in the new version that can affect vulnerability exposure (authn/authz logic, crypto/TLS handling, deserialization/parsing, input validation/sanitization, dependency graph updates, default security settings, sandboxing/isolation, permission scopes).
- Explain whether the internal changes reduce, preserve, or increase risk for this repository usage.
- Explicitly call out any potential regressions or newly introduced attack surface.

#### 3c: Usage Analysis

1. Search the repository for all places the dependency is used. The search method depends on the ecosystem:
   - **GitHub Actions**: `grep -rn '{owner}/{repo}' .github/workflows/ --include='*.yml' --include='*.yaml'`
   - **Go**: `grep -rn '{module}' --include='*.go'` (look for import statements)
   - **npm/Node**: `grep -rn "require('{package}')\|from '{package}'" --include='*.js' --include='*.ts' --include='*.mjs' --include='*.cjs'`
   - **Python**: `grep -rn "import {package}\|from {package}" --include='*.py'`
   - **Java**: `grep -rn '{groupId}' --include='*.java' --include='*.kt' --include='*.gradle' --include='*.xml'`
2. For each usage, note:
   - Which files and modules use it
   - What APIs, functions, or features are consumed
   - For GitHub Actions: what inputs are passed and outputs consumed
   - For GitHub Actions: what events trigger the workflow

3. Cross-reference the usage against the changelog:
   - Are any APIs, inputs, or features used by this repo deprecated or removed in the new version?
   - Are there breaking changes to consumed interfaces?
   - Are there new required configuration options that are not provided?

#### 3d: Testability Assessment

1. Check the trigger events for each workflow that uses the updated dependency.
2. If a workflow is **only** triggered by `push` (to main/default branch), `release`, `schedule`, or `workflow_dispatch`, it **cannot be validated by the PR itself**. Flag this as higher risk.
3. If a workflow is triggered by `pull_request` or `pull_request_target`, it can be exercised in the PR context.

#### 3e: Pin Format Check (plugin / action SHA-or-tag pins)

When the bump is a **plugin or Action** pin that uses a SHA or mutable tag (not an image/env pin):
1. Check if the update moves from a SHA-pinned version to a mutable tag (higher risk).
2. Check if the update moves from one mutable tag to another mutable tag (moderate risk).
3. SHA-to-SHA or tag-to-SHA-pinned updates are preferred.
4. Mutable tags under **`github/*`**, **`actions/*`**, and **`elastic/*`** are **accepted** for pin-format reporting (document as ⚠️ Mutable tag — accepted namespace). Other namespaces remain ⚠️ Mutable tag without that acceptance note.

Pin-format warnings are **advisory only** for labeling — report them in the analysis table; they must **not** by themselves withhold `oblt-aw/ai/merge-ready`.

Skip this section for pure CI/container/snapshot **image** identifier or env pin bumps.

#### 3f: Ecosystem-Specific Guidance

Apply the following additional checks based on the dependency ecosystem:

**Go modules:**
- Check if this is a major version bump (e.g. v1 → v2) — Go major versions change the import path, which is a breaking change requiring code updates across the repo.
- For indirect dependency updates, note that these are transitive and generally lower risk.
- Check for `// Deprecated:` annotations in the module if accessible.

**npm / Node packages:**
- Check if this is a major semver bump — major versions typically signal breaking changes.
- Look for peer dependency conflicts that may arise from the update.
- For `devDependencies`, note that these only affect development and CI, not production.

**Python packages (pip, Poetry, uv):**
- Check if this is a major version bump — may indicate breaking API changes.
- Check for minimum Python version requirements that may have changed.
- For packages with native extensions (e.g. `numpy`, `cryptography`), note potential build or platform compatibility changes.

**Java / Kotlin (Maven, Gradle):**
- Check if this is a major version bump — may indicate breaking API changes.
- Note if the groupId or artifactId changed (dependency relocation).
- For Spring or framework dependencies, check for minimum JDK version changes.

### Step 4: Determine Labels (`oblt-aw/ai/merge-ready`)

The only classification label this Observability-owned workflow may apply is **`oblt-aw/ai/merge-ready`**.

First assign an overall risk level for the PR: **low**, **low-to-moderate**, **moderate**, or **high**, using the CVE-focused analysis above (scope of vulnerable surface in this repo, quality of the fix, blast radius, and whether behavior changes are contained).

**Risk ceiling (Effective Dependency Review Policy):** When additional-instructions include an **Effective Dependency Review Policy** section, its **max-merge-ready-risk** value is the highest overall risk band that may receive the label. Compare overall risk to that ceiling:

| `max-merge-ready-risk` (APM) | Overall risk bands that may receive `oblt-aw/ai/merge-ready` |
| --- | --- |
| `low` | **low** only |
| `low-to-moderate` (default when policy is omitted) | **low**, **low-to-moderate** |
| `moderate` | **low**, **low-to-moderate**, **moderate** |

**`high` is never merge-ready-eligible** and cannot be set as `max-merge-ready-risk`. If the Effective Policy section is missing, treat the ceiling as **`low-to-moderate`**.

**Unavailable upstream release notes** (after Step 3b fallbacks) must **not** by themselves raise overall risk above **low-to-moderate**, must **not** be recorded as Breaking changes ⚠️, and must **not** cause you to withhold `oblt-aw/ai/merge-ready` when the other Step 4 gates pass. Prefer **low** when local usage is stable and the bump is clearly CI/dev-only or otherwise contained; use **low-to-moderate** when notes are missing but residual uncertainty remains — still apply the label when the gates below are met.

Apply `oblt-aw/ai/merge-ready` when ALL of the following are true:
- Overall risk is at or below **max-merge-ready-risk** from the Effective Dependency Review Policy (including when changelogs mention CVEs, GHSAs, or security fixes—those entries do **not** disqualify the label within the allowed bands; they must still be documented in your analysis).
- No breaking changes to APIs, inputs, or features used by this repository (judge from local usage cross-checked with whatever changelog content Step 3b returned; missing notes alone are not a breaking change).

**Secondary ecosystem checks are advisory only** for labeling. Still evaluate and show them in the analysis table (Actions commit verification per Step 3a / `actions-commit-verification.json`, pin format when Step 3e applies including accepted mutable-tag namespaces, testable in PR / not testable, etc.). Failed, warned, or inconclusive results — including `verified: false`, inconclusive verification, mutable tags, and “not testable in PR” — must **not** withhold `oblt-aw/ai/merge-ready` when the risk ceiling and breaking-change gates pass.

Minor behavioral changes (e.g. ignore-pattern handling, formatting) that do not affect this repo's usage do NOT disqualify the label when overall risk is within the Effective Policy ceiling.

When overall risk is within the Effective Policy ceiling and there are no breaking changes affecting this repo, you **MUST** call `add_labels` with `oblt-aw/ai/merge-ready`. Soft-withholding the label “because changelog was incomplete” or “because an ecosystem check warned” while claiming an eligible risk band is forbidden.

Do NOT add `oblt-aw/ai/merge-ready` when: overall risk is above **max-merge-ready-risk** (or is **high**), or breaking changes affect this repo.

Missing Actions verification data (`verified: null` / missing pin / collector error) is **not** an automatic moderate-risk or soft “withhold label while claiming eligible risk” outcome — use `missing_data` / `report_incomplete` per Step 3a, then continue labeling from the risk ceiling and breaking-change gates.

### Step 5: Post Analysis Comment

Call `add_comment` on the PR with a structured analysis. Use the following format:

> ## Dependency Update Analysis
>
> **Summary**: [One-line summary of the update and overall risk assessment]
>
> ### [Dependency 1: package vOLD → vNEW]
>
> **Ecosystem**: [GitHub Actions / Go / npm / Python / Java / Terraform / OPA / pre-commit / CI image pin / other]
>
> | Check | Result |
> | --- | --- |
> | Breaking changes | ✅ None found / ⚠️ Found (details below) |
> | Testable in PR | ✅ Yes / ⚠️ No — workflow only runs on [events] |
> | Commit verified | ✅ Yes / ⚠️ No / ⚠️ Unavailable *(GitHub Actions only; from `actions-commit-verification.json`)* |
> | Pin format | ✅ SHA-pinned / ⚠️ Mutable tag *(GitHub Actions / plugin SHA-or-tag pins only)* |
>
> Only include rows relevant to the dependency ecosystem. For example, "Commit verified" and "Pin format" only apply when Step 3a / 3e apply.
> For **Breaking changes**: use ✅ when local usage shows no break against consumed APIs/hooks/inputs. Do **not** put “upstream release notes unavailable” in this cell — put that note under Changelog highlights instead.
>
> <details>
> <summary>Changelog highlights (vOLD → vNEW)</summary>
>
> [Key changes from release notes, or an explicit note that upstream notes were unavailable after MCP + web-fetch + local metadata fallbacks]
> </details>
>
> <details>
> <summary>Usage in this repository</summary>
>
> [List of files/modules using this dependency and relevant APIs/inputs/outputs]
> </details>
>
> <details>
> <summary>Compatibility assessment</summary>
>
> [Analysis of whether current usage is compatible with the new version, including ecosystem-specific notes]
> </details>
>
> ### Labels Applied
> [List of labels applied and why, or "No labels applied"]

If the analysis found no issues, keep the comment concise — do not pad with unnecessary detail.

### Step 6: Apply Labels

Label application (mandatory):
- When ALL criteria for `oblt-aw/ai/merge-ready` are met, you MUST call `add_labels` with that label. Do not only recommend it in the comment; apply it via the add_labels tool.
- The comment's "Labels Applied" section must reflect labels you actually applied via add_labels, not merely recommended. If you applied a label, say so; if you did not apply any, say "No labels applied."

${{ inputs.additional-instructions }}
