#!/usr/bin/env bash
# Copyright 2026-2027 Elasticsearch B.V.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

# Fail-closed helpers: require a non-author APPROVED review for the PR head.
# Source this file; do not execute it directly.
#
# Exit codes for automerge_assert_pr_has_approved_review:
#   0 — non-author APPROVED (latest decisive) for head_sha
#   2 — lookup succeeded; no matching approval (missing_approval)
#   1 — could not verify (API error, invalid args, etc.)

# Print the live PR head SHA (40-hex) or return 1.
automerge_fetch_pr_head_sha() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local head_sha
  head_sha="$(gh api "repos/${repo}/pulls/${pr_number}" --jq '.head.sha // empty')" || {
    echo "Failed to fetch head SHA for ${repo}#${pr_number}." >&2
    return 1
  }
  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_fetch_pr_head_sha: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi
  printf '%s\n' "${head_sha}"
}

# Fail unless expected_sha matches the live PR head (stale workflow re-run / race).
automerge_require_pr_head_sha() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local expected_sha="${3:?expected sha required}"
  local live_sha
  if [[ ! "${expected_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_require_pr_head_sha: expected 40-hex sha, got: ${expected_sha}" >&2
    return 1
  fi
  live_sha="$(automerge_fetch_pr_head_sha "${repo}" "${pr_number}")" || return 1
  if [[ "${live_sha}" != "${expected_sha}" ]]; then
    echo "PR head moved: live=${live_sha} expected=${expected_sha} for ${repo}#${pr_number}." >&2
    return 1
  fi
  return 0
}

# True when reviews_json has a non-author whose latest decisive review on head_sha
# is APPROVED. Decisive states: APPROVED, CHANGES_REQUESTED, DISMISSED.
# Later COMMENTED / PENDING reviews do not clear an earlier approval.
automerge_reviews_have_non_author_approval() {
  local reviews_json="${1:?reviews json required}"
  local author_login="${2:?author login required}"
  local head_sha="${3:?head sha required}"
  local match
  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_reviews_have_non_author_approval: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi
  # gh api --paginate emits one JSON array per page; slurp+add before grouping
  # so APPROVED on page N and CHANGES_REQUESTED on page N+1 resolve correctly.
  match="$(printf '%s' "${reviews_json}" | jq -sr \
    --arg author "${author_login}" \
    --arg sha "${head_sha}" \
    '
    (add // [])
    | [.[]
      | select((.user.login // "") != $author)
      | select((.commit_id // "") == $sha)
      | . + {state_u: ((.state // "") | ascii_upcase)}
    ]
    | group_by(.user.login)
    | map(
        sort_by(.id)
        | map(select(
            .state_u == "APPROVED"
            or .state_u == "CHANGES_REQUESTED"
            or .state_u == "DISMISSED"
          ))
        | last
      )
    | map(select(. != null and .state_u == "APPROVED"))
    | first
    | .id // empty
    ')"
  [[ -n "${match}" && "${match}" != "null" ]]
}

# Fetch PR reviews and fail closed unless a non-author APPROVED review exists for head_sha.
# Prints ASSERT_REASON=ok|missing_approval|verify_failed on stdout for workflow wiring.
automerge_assert_pr_has_approved_review() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local author_login="${3:?author login required}"
  local head_sha="${4:?head sha required}"
  local reviews_json
  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "ASSERT_REASON=verify_failed"
    echo "automerge_assert_pr_has_approved_review: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi
  reviews_json="$(gh api "repos/${repo}/pulls/${pr_number}/reviews" --paginate)" || {
    echo "ASSERT_REASON=verify_failed"
    echo "Failed to list reviews for ${repo}#${pr_number}." >&2
    return 1
  }
  if automerge_reviews_have_non_author_approval "${reviews_json}" "${author_login}" "${head_sha}"; then
    echo "ASSERT_REASON=ok"
    echo "Found non-author APPROVED review for ${repo}#${pr_number} at ${head_sha}."
    return 0
  fi
  echo "ASSERT_REASON=missing_approval"
  echo "Missing APPROVE review: expected a non-author GitHub review with state APPROVED for head ${head_sha} on ${repo}#${pr_number} (COMMENT-only or no review does not satisfy MERGE_REQUIRED_APPROVALS)." >&2
  return 2
}

# Effective required-approval logins from AUTOMERGE_REQUIRED_APPROVAL_LOGINS_JSON.
# Empty / unset / invalid ⇒ empty array (gate off).
automerge_effective_required_approval_logins_json() {
  local raw="${AUTOMERGE_REQUIRED_APPROVAL_LOGINS_JSON:-}"
  local parsed=""
  if [[ -n "${raw}" ]]; then
    parsed="$(printf '%s' "${raw}" | jq -c '
      if type == "array" then
        [
          .[]
          | select(type == "string" and . != "")
          | if test("^app/"; "i") then (sub("^app/"; "") + "[bot]") else . end
        ]
        | unique
      else
        []
      end' 2>/dev/null)" || parsed=""
  fi
  if [[ -z "${parsed}" ]]; then
    printf '[]\n'
    return 0
  fi
  printf '%s\n' "${parsed}"
}

# Classify required-login approvals for head_sha.
# Prints one of: ok | missing:<login> | rejected:<login>
# Exit 0 always when classification succeeds; exit 1 on invalid args / jq failure.
automerge_reviews_required_login_status() {
  local reviews_json="${1:?reviews json required}"
  local head_sha="${2:?head sha required}"
  local logins_json="${3:?logins json required}"
  local status
  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_reviews_required_login_status: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi
  status="$(printf '%s' "${reviews_json}" | jq -sr \
    --arg sha "${head_sha}" \
    --argjson logins "${logins_json}" \
    '
    ($logins | if type == "array" then . else [] end) as $need
    | if ($need | length) == 0 then "ok"
      else
        (add // []) as $all
        | ($all
          | [.[]
            | select((.commit_id // "") == $sha)
            | . + {
                login: ((.user.login // "")
                  | if test("^app/"; "i") then (sub("^app/"; "") + "[bot]") else . end),
                state_u: ((.state // "") | ascii_upcase)
              }
            ]
          | group_by(.login)
          | map(
              sort_by(.id)
              | map(select(
                  .state_u == "APPROVED"
                  or .state_u == "CHANGES_REQUESTED"
                  or .state_u == "DISMISSED"
                ))
              | last
            )
          | map(select(. != null))
          | map({key: .login, value: .state_u})
          | from_entries
        ) as $latest
        # Rejection must win over missing: scanning logins in order and
        # short-circuiting on the first gap can soft-defer a head that another
        # required reviewer already rejected.
        | ($need | map({
            login: .,
            state: ($latest[.] // "")
          })) as $rows
        | ([$rows[] | select(
            .state == "CHANGES_REQUESTED" or .state == "DISMISSED"
          )] | first) as $rej
        | if $rej != null then "rejected:" + $rej.login
          else
            ([$rows[] | select(.state != "APPROVED")] | first) as $miss
            | if $miss != null then "missing:" + $miss.login else "ok" end
          end
      end
    ')" || {
    echo "automerge_reviews_required_login_status: jq failed" >&2
    return 1
  }
  printf '%s\n' "${status}"
}

# Re-check policy required logins for head_sha.
# Exit codes:
#   0 — all required logins APPROVED (or gate off)
#   2 — missing required approval (soft-defer)
#   3 — required reviewer CHANGES_REQUESTED / DISMISSED (fail closed)
#   1 — verify failed
# Prints ASSERT_REASON=ok|missing_required_approval|rejected_required_approval|verify_failed
automerge_assert_required_approval_logins() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local head_sha="${3:?head sha required}"
  local logins_json
  local reviews_json
  local status
  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "ASSERT_REASON=verify_failed"
    echo "automerge_assert_required_approval_logins: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi
  logins_json="$(automerge_effective_required_approval_logins_json | tr -d '\n')"
  if [[ "$(printf '%s' "${logins_json}" | jq 'length')" -eq 0 ]]; then
    echo "ASSERT_REASON=ok"
    return 0
  fi
  reviews_json="$(gh api "repos/${repo}/pulls/${pr_number}/reviews" --paginate)" || {
    echo "ASSERT_REASON=verify_failed"
    echo "Failed to list reviews for required approvals on ${repo}#${pr_number}." >&2
    return 1
  }
  status="$(automerge_reviews_required_login_status \
    "${reviews_json}" "${head_sha}" "${logins_json}")" || {
    echo "ASSERT_REASON=verify_failed"
    return 1
  }
  case "${status}" in
    ok)
      echo "ASSERT_REASON=ok"
      echo "All required approval logins APPROVED for ${repo}#${pr_number} at ${head_sha}."
      return 0
      ;;
    missing:*)
      echo "ASSERT_REASON=missing_required_approval"
      echo "Missing required APPROVED review from ${status#missing:} for head ${head_sha} on ${repo}#${pr_number}." >&2
      return 2
      ;;
    rejected:*)
      echo "ASSERT_REASON=rejected_required_approval"
      echo "Required reviewer ${status#rejected:} has CHANGES_REQUESTED or DISMISSED for head ${head_sha} on ${repo}#${pr_number}." >&2
      return 3
      ;;
    *)
      echo "ASSERT_REASON=verify_failed"
      echo "Unexpected required-approval status: ${status}" >&2
      return 1
      ;;
  esac
}
