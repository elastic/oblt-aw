---
# Elastic-specific: mint an OIDC ephemeral GitHub token in each token-consuming job.
# Requires Elastic TokenPolicy / ephemeral-token infrastructure (create-token).
#
# Resolve the policy id from (first match wins):
# 1. Job/workflow env WORKFLOW_TOKEN_POLICY (explicit id)
# 2. Job/workflow env WORKFLOW_TOKEN_POLICY_CONFIG (JSON path with
#    "workflow-token-policy", e.g. config/onboard-repository.json or config/e2e.json)
#
# When WORKFLOW_TOKEN_POLICY_CONFIG is set but the file is not on disk yet
# (create-token often runs before checkout), the resolve step loads the file
# via the GitHub Contents API at github.sha.
#
# Importing workflows must set one of those env vars (workflow- or job-level)
# and grant permissions.id-token: write.
#
# Author mixed github-token expressions on tools/checkout (gh-aw >= v0.89.21):
#   ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
# (and the MCP chain for tools.github.github-token). For safe-outputs.github-token use
# secrets.* only: conclusion shares that expression and cannot mint create-token
# (gh-aw >= v1.3.x). When checkout uses step-output tokens, also set
# detection-github-token to secrets.* only (gh-aw >= v1.5): threat detection
# cannot replay agent-only step outputs. make compile-aw still runs
# scripts/wire_ephemeral_token.py for compiler-emitted env token bindings inside
# minting jobs and to add id-token: write.
#
# Resolve + create-token steps are defined once (YAML anchors) and reused per job.
# Do not attach these steps to jobs.conclusion: gh-aw >= v1.3.x rejects user-provided
# steps on conclusion (use a separate job or session grader if conclusion must mint).
jobs:
  activation:
    pre-steps:
      - &resolve-token-policy
        name: Resolve ephemeral token policy
        id: resolve-token-policy
        env:
          WORKFLOW_TOKEN_POLICY: ${{ env.WORKFLOW_TOKEN_POLICY }}
          WORKFLOW_TOKEN_POLICY_CONFIG: ${{ env.WORKFLOW_TOKEN_POLICY_CONFIG }}
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -euo pipefail
          POLICY="${WORKFLOW_TOKEN_POLICY:-}"
          if [[ -z "${POLICY}" && -n "${WORKFLOW_TOKEN_POLICY_CONFIG:-}" ]]; then
            if [[ -f "${WORKFLOW_TOKEN_POLICY_CONFIG}" ]]; then
              POLICY="$(jq -r '."workflow-token-policy" // empty' "${WORKFLOW_TOKEN_POLICY_CONFIG}")"
            else
              POLICY="$(gh api "repos/${GITHUB_REPOSITORY}/contents/${WORKFLOW_TOKEN_POLICY_CONFIG}?ref=${GITHUB_SHA}" \
                --jq '.content' | base64 -d | jq -r '."workflow-token-policy" // empty')"
            fi
          fi
          if [[ -z "${POLICY}" ]]; then
            echo "::notice::No workflow-token-policy resolved; create-token will be skipped"
          fi
          echo "token-policy=${POLICY}" >> "${GITHUB_OUTPUT}"
      - &create-ephemeral-token
        name: Create ephemeral GitHub token
        id: create-token
        if: ${{ steps.resolve-token-policy.outputs.token-policy != '' }}
        uses: elastic/oblt-actions/github/create-token@v1
        with:
          token-policy: ${{ steps.resolve-token-policy.outputs.token-policy }}
  agent:
    pre-steps:
      - *resolve-token-policy
      - *create-ephemeral-token
  safe_outputs:
    pre-steps:
      - *resolve-token-policy
      - *create-ephemeral-token
---
