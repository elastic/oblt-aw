---
checkout:
  - fetch-depth: 0
  - repository: elastic/catalog-info
    path: repos/catalog-info
    # Agent may mint create-token; detection cannot replay step outputs (gh-aw >= v1.5).
    github-token: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    detection-github-token: ${{ secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
  - repository: elastic/observability-github-settings
    path: repos/observability-github-settings
    github-token: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    detection-github-token: ${{ secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
  - repository: elastic/observability-github-secrets
    path: repos/observability-github-secrets
    github-token: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    detection-github-token: ${{ secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
steps:
  - name: Require onboard label for edited events
    if: github.event.action == 'edited'
    env:
      ISSUE_LABELS: ${{ join(github.event.issue.labels.*.name, ',') }}
    run: |
      set -euo pipefail
      # Defense in depth: gh-aw names-filter is labeled-only; Makefile also patches job if.
      if [[ ",${ISSUE_LABELS}," != *",oblt-aw/onboard/repository,"* ]]; then
        echo "::error::edited event without label oblt-aw/onboard/repository; refusing to run"
        exit 1
      fi
  - name: Parse onboard issue phase and repository
    id: onboard-phase
    env:
      GH_TOKEN: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
      ISSUE_NUMBER: ${{ github.event.issue.number || github.event.client_payload.issue_number }}
      ONBOARD_ORG_SUFFIX: ${{ env.ONBOARD_ORG_SUFFIX }}
    run: |
      set -euo pipefail
      if [[ -z "${ISSUE_NUMBER}" ]]; then
        echo "::error::No issue number on event (issue or client_payload.issue_number required)"
        exit 1
      fi
      # CRLF-safe field parse (blank lines after ### headings must not yield empty repo).
      body="$(gh api "repos/${GITHUB_REPOSITORY}/issues/${ISSUE_NUMBER}" --jq '.body // ""')"
      eval "$(printf '%s\n' "$body" | python3 scripts/onboard_parse_issue_fields.py)"
      repo="${repository:-}"
      org_key="${org_key:-}"
      phase="${phase:-1}"
      phase2="${phase2_checked:-0}"
      if [[ -z "$repo" ]]; then
        echo "::warning::Could not parse elastic/<repo> from issue body"
      fi
      if [[ -z "$org_key" ]]; then
        echo "::warning::Could not parse Organization key (docs|obs|security) from issue body"
      fi
      # Platform repos always; append this issue's validated consumer only (never elastic/*).
      allowed_repos="elastic/catalog-info,elastic/oblt-aw,elastic/observability-github-secrets,elastic/observability-github-settings"
      if [[ -n "$repo" ]]; then
        allowed_repos="${allowed_repos},${repo}"
      fi
      # Exact private: tags for write-sink.accept (same repos; no wildcard).
      allowed_repos_json="["
      allowed_sinks_json="["
      first=1
      IFS=',' read -ra _allowed_repos <<< "${allowed_repos}"
      for r in "${_allowed_repos[@]}"; do
        if [[ "${first}" -eq 1 ]]; then
          first=0
        else
          allowed_repos_json+=","
          allowed_sinks_json+=","
        fi
        allowed_repos_json+="\"${r}\""
        allowed_sinks_json+="\"private:${r}\""
      done
      allowed_repos_json+="]"
      allowed_sinks_json+="]"
      {
        echo "repository=${repo}"
        echo "org_key=${org_key}"
        echo "phase=${phase}"
        echo "phase2_checked=${phase2}"
        echo "allowed_repos=${allowed_repos}"
        echo "allowed_repos_json=${allowed_repos_json}"
        echo "allowed_sinks_json=${allowed_sinks_json}"
      } >> "$GITHUB_OUTPUT"
      echo "Parsed repository='${repo}' org_key='${org_key}' phase=${phase} phase2_checked=${phase2} allowed_repos=${allowed_repos}"
      # This lock owns one onboard suffix (docs, obs, or security).
      suffix="${ONBOARD_ORG_SUFFIX:-}"
      if [[ -z "${suffix}" ]]; then
        echo "::error::ONBOARD_ORG_SUFFIX is not set on this onboard lock"
        exit 1
      fi
      case "${org_key}" in
        docs) mapped="docs" ;;
        obs) mapped="obs" ;;
        security) mapped="security" ;;
        *)
          echo "::error::Unsupported Organization key '${org_key}'"
          exit 1
          ;;
      esac
      if [[ "${mapped}" != "${suffix}" ]]; then
        echo "::error::org_key=${org_key} maps to ${mapped} but this lock is ${suffix} (router bug?)"
        exit 1
      fi
  - name: Resolve sticky phase update comment
    id: phase-comment
    env:
      GH_TOKEN: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
      ISSUE_NUMBER: ${{ github.event.issue.number || github.event.client_payload.issue_number }}
      PHASE: ${{ steps.onboard-phase.outputs.phase }}
    run: |
      set -euo pipefail
      python3 scripts/onboard_phase_comment.py \
        --repo "${GITHUB_REPOSITORY}" \
        --issue-number "${ISSUE_NUMBER}" \
        --phase "${PHASE}" \
        --github-output
  # Host owns Phase 2 abort uncheck (fresh issue body) so the agent never queues a
  # whole-body update-issue that can race with maintainer edits in safe_outputs.
  - name: Enforce Phase 2 catalog and Vault gate
    id: phase2-gate
    if: >-
      steps.onboard-phase.outputs.phase2_checked == '1' &&
      steps.onboard-phase.outputs.repository != '' &&
      steps.onboard-phase.outputs.org_key != ''
    env:
      GH_TOKEN: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
      ISSUE_NUMBER: ${{ github.event.issue.number || github.event.client_payload.issue_number }}
      CONSUMER_REPO: ${{ steps.onboard-phase.outputs.repository }}
      ORG_KEY: ${{ steps.onboard-phase.outputs.org_key }}
      CATALOG_ROOT: repos/catalog-info
      TOKEN_POLICY: ${{ steps.resolve-token-policy.outputs.token-policy }}
      PHASE2_VAULT_ATTEMPTS: "30"
      PHASE2_VAULT_SLEEP_SECONDS: "60"
    run: |
      set -euo pipefail
      # Trusted host writes must hit api.github.com directly. After Start DIFC Proxy,
      # GITHUB_API_URL points at localhost and REST writes return github_api_write_denied.
      gh_host_write() {
        env -u HTTPS_PROXY -u HTTP_PROXY -u ALL_PROXY \
          -u https_proxy -u http_proxy -u all_proxy \
          GITHUB_API_URL="https://api.github.com" \
          GITHUB_GRAPHQL_URL="https://api.github.com/graphql" \
          GH_HOST="github.com" \
          "$@"
      }
      abort_phase2() {
        local reason="$1"
        printf 'aborted\n' > .onboard-phase2-host-aborted
        local open_pr_url=""
        open_pr_url="$(gh pr list --repo elastic/catalog-info --state open --limit 20 \
          --json number,title,url 2>/dev/null \
          | jq -r --arg repo "${CONSUMER_REPO}" \
            '[.[] | select(.title | startswith("[oblt-aw][onboard]")) | select(.title | contains($repo))] | .[0].url // empty' \
          || true)"
        local body
        body="$(gh api "repos/${GITHUB_REPOSITORY}/issues/${ISSUE_NUMBER}" --jq '.body // ""')"
        if printf '%s\n' "${body}" | grep -Eq -- '^[[:space:]]*-[[:space:]]*\[[xX]\][[:space:]]*\*\*Phase 2'; then
          local updated
          updated="$(printf '%s\n' "${body}" | awk '
            {
              line=$0
              if (line ~ /^[[:space:]]*-[[:space:]]*\[[xX]\][[:space:]]*\*\*Phase 2/) {
                sub(/\[[xX]\]/, "[ ]", line)
              }
              print line
            }
          ')"
          jq -n --arg body "${updated}" '{body:$body}' \
            | gh_host_write gh api "repos/${GITHUB_REPOSITORY}/issues/${ISSUE_NUMBER}" -X PATCH --input -
          local comment="Phase 2 was aborted on the host: ${reason}."
          if [[ -n "${open_pr_url}" ]]; then
            comment+=" Open catalog PR: ${open_pr_url}."
          fi
          comment+=" Merge the Phase 1 catalog-info PR (consumer TokenPolicy + onboard-agent and org-scoped sync/distribute/settings selectors), wait for vault-realizer, then check Phase 2 again (or wait for onboard-phase2-ready to retry)."
          jq -n --arg body "${comment}" '{body:$body}' \
            | gh_host_write gh api "repos/${GITHUB_REPOSITORY}/issues/${ISSUE_NUMBER}/comments" -X POST --input -
        else
          echo "Phase 2 already unchecked; skipping issue rewrite"
        fi
        # Poller removes awaiting-catalog after a successful dispatch. Re-arm so
        # scheduled polls can check Phase 2 again once Vault can mint access.
        jq -n --arg label "oblt-aw/onboard/awaiting-catalog" '{labels:[$label]}' \
          | gh_host_write gh api "repos/${GITHUB_REPOSITORY}/issues/${ISSUE_NUMBER}/labels" \
            -X POST --input -
        echo "aborted=true" >> "${GITHUB_OUTPUT}"
        echo "vault_token=" >> "${GITHUB_OUTPUT}"
        echo "::notice::Phase 2 aborted on host (${reason}); re-armed awaiting-catalog"
      }
      # Onboard-agent + org-scoped sync/distribute/settings selectors.
      if ! python3 scripts/onboard_phase1_catalog_ready.py \
        --catalog-root "${CATALOG_ROOT}" \
        --org-key "${ORG_KEY}" \
        --repository "${CONSUMER_REPO}"; then
        abort_phase2 "Phase 1 catalog incomplete for ${CONSUMER_REPO} (org-key=${ORG_KEY}) on catalog-info default branch"
        exit 0
      fi
      # Poll mint + consumer access: merge ≠ Vault-ready (vault-realizer lag).
      if [[ -z "${TOKEN_POLICY}" ]]; then
        abort_phase2 "No onboard workflow-token-policy resolved; cannot probe Vault readiness"
        exit 0
      fi
      vault_out="$(mktemp)"
      if GITHUB_OUTPUT="${vault_out}" python3 scripts/onboard_phase2_vault_ready.py \
        --repository "${CONSUMER_REPO}" \
        --token-policy "${TOKEN_POLICY}" \
        --remint \
        --attempts "${PHASE2_VAULT_ATTEMPTS}" \
        --sleep-seconds "${PHASE2_VAULT_SLEEP_SECONDS}"; then
        vault_token="$(grep -E '^token=' "${vault_out}" | tail -n1 | sed 's/^token=//')"
        rm -f "${vault_out}"
        if [[ -z "${vault_token}" ]]; then
          abort_phase2 "Vault probe succeeded but no token was emitted for ${CONSUMER_REPO}"
          exit 0
        fi
        echo "::add-mask::${vault_token}"
        rm -f .onboard-phase2-host-aborted
        echo "aborted=false" >> "${GITHUB_OUTPUT}"
        echo "vault_token=${vault_token}" >> "${GITHUB_OUTPUT}"
        echo "Phase 2 gate passed for ${CONSUMER_REPO} (org-key=${ORG_KEY}; Vault consumer access confirmed)"
      else
        rm -f "${vault_out}"
        abort_phase2 "TokenPolicy selectors are in catalog-info git but Vault cannot yet mint access to ${CONSUMER_REPO} (onboard policy ${TOKEN_POLICY})"
        exit 0
      fi
  # Do not use actions/checkout here: it suppresses gh-aw's default workflow-repo checkout.
  # Authenticated host clone keeps persist-credentials out of the agent sandbox.
  - name: Checkout consumer repository for Phase 2
    id: checkout-consumer
    if: >-
      steps.onboard-phase.outputs.phase == '2'
      && steps.onboard-phase.outputs.repository != ''
      && steps.phase2-gate.outputs.aborted != 'true'
    continue-on-error: true
    env:
      CONSUMER_REPO: ${{ steps.onboard-phase.outputs.repository }}
      GH_TOKEN: ${{ steps.phase2-gate.outputs.vault_token || steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    run: |
      set -euo pipefail
      rm -rf repos/consumer
      mkdir -p repos
      # Transient Authorization header only (never embed the token in the remote URL).
      # On any failure, remove a partial checkout so the agent never sees credentials.
      cleanup() {
        local ec=$?
        if [[ "${ec}" -ne 0 && -e repos/consumer ]]; then
          rm -rf repos/consumer
        fi
      }
      trap cleanup EXIT
      auth_header="AUTHORIZATION: basic $(printf 'x-access-token:%s' "${GH_TOKEN}" | base64 | tr -d '\n')"
      git -c "http.https://github.com/.extraheader=${auth_header}" \
        clone --depth 1 "https://github.com/${CONSUMER_REPO}.git" repos/consumer
      # Defense in depth: ensure origin has no embedded credentials.
      git -C repos/consumer remote set-url origin "https://github.com/${CONSUMER_REPO}.git"
      git -C repos/consumer config --unset-all "http.https://github.com/.extraheader" 2>/dev/null || true
      echo "Checked out ${CONSUMER_REPO} into repos/consumer (no credentials in remote URL)"
  - name: Resolve agent GitHub token
    id: agent-github-token
    env:
      VAULT_TOKEN: ${{ steps.phase2-gate.outputs.vault_token }}
      CREATE_TOKEN: ${{ steps.create-token.outputs.token }}
    run: |
      set -euo pipefail
      # Prefer the Phase 2 Vault remint (consumer access) when the gate ran.
      token="${VAULT_TOKEN:-}"
      if [[ -z "${token}" ]]; then
        token="${CREATE_TOKEN:-}"
      fi
      if [[ -z "${token}" ]]; then
        echo "::error::No agent GitHub token from phase2-gate or create-token"
        exit 1
      fi
      echo "::add-mask::${token}"
      echo "token=${token}" >> "${GITHUB_OUTPUT}"
tools:
  github:
    # Prefer resolved Phase 2 remint / create-token (gh-aw allows one steps.* then secrets).
    github-token: ${{ steps.agent-github-token.outputs.token || secrets.GH_AW_GITHUB_MCP_SERVER_TOKEN || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
    toolsets: [repos, issues, pull_requests, search, actions]
    # min-integrity: none must live on each thin lock frontmatter (docs/obs/security).
    # An override here loses to obs-defaults when imported.
    # Compile-time floor: platform only (DIFC starts before parse). MCP gateway is
    # patched at runtime to platform + this issue's consumer (never elastic/*).
    allowed-repos:
      - "elastic/catalog-info"
      - "elastic/oblt-aw"
      - "elastic/observability-github-secrets"
      - "elastic/observability-github-settings"
  bash: true
  web-fetch:
network:
  allowed:
    - github
    - local
    - "docs.elastic.dev"
safe-outputs:
  activation-comments: false
  # Secrets only: conclusion consumes this expression and cannot mint create-token (gh-aw >= v1.3.x).
  # safe_outputs still prefers the minted token via wire_ephemeral_token.py after compile.
  github-token: ${{ secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
  add-comment:
    max: 2
    issues: true
    pull-requests: false
    discussions: false
    # "*" is required so the agent can pass comment_id (phase sticky upsert).
    # Host step phase-comment allowlists the existing Phase N comment id.
    # Agent must pass item_number (issue) on create; comment_id when updating.
    target: "*"
    allows-comment-ids:
      - ${{ steps.phase-comment.outputs.allows_comment_ids }}
  create-pull-request:
    draft: false
    # Phase 1: catalog (+ optional allowlist gap-fill).
    # Phase 2: registration, settings, secrets, CODEOWNERS, Renovate (+ optional catalog gap-fill).
    max: 7
    auto-close-issue: false
    title-prefix: "[oblt-aw][onboard] "
    # Platform repos + this issue's consumer only (from parse step); not elastic/*.
    allowed-repos: ${{ steps.onboard-phase.outputs.allowed_repos }}
---
