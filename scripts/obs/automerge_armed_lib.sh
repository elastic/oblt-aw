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

# Shared helpers for automerge arm → deferred merge (marker + REST error class).
# Source this file; do not execute it directly.

AUTOMERGE_ARMED_BOT='github-actions[bot]'
AUTOMERGE_MERGE_READY_LABEL='oblt-aw/ai/merge-ready'
AUTOMERGE_DEFAULT_TRUSTED_LABEL_ACTOR='elastic-vault-github-plugin-prod[bot]'
# Optional JSON array of trigger labels (from consumer automerge policy). Defaults to
# merge-ready only when unset or invalid so older callers keep working.
AUTOMERGE_TRIGGER_LABELS_JSON="${AUTOMERGE_TRIGGER_LABELS_JSON:-}"
# Optional JSON array of trusted label appliers. Empty/unset disables the
# provenance gate (backward compatible). When set, vault bot is always trusted.
AUTOMERGE_LABEL_ACTORS_JSON="${AUTOMERGE_LABEL_ACTORS_JSON:-}"

# Optional JSON array of allowed UTC weekdays (from consumer automerge policy).
# Empty / unset / invalid ⇒ unrestricted. Production merge paths should pass the
# trusted resolve output; AUTOMERGE_DISCOVER_UTC_WEEKDAY overrides "today" for tests.
AUTOMERGE_ALLOWED_DAYS_JSON="${AUTOMERGE_ALLOWED_DAYS_JSON:-}"
# Optional JSON array of required review logins (from required-approvals.logins).
# Empty / unset ⇒ gate off. Production merge paths pass trusted resolve output.
AUTOMERGE_REQUIRED_APPROVAL_LOGINS_JSON="${AUTOMERGE_REQUIRED_APPROVAL_LOGINS_JSON:-}"
# When true/1/yes, merge waits until GitHub Enable auto-merge is on for the PR.
# Unreadable auto_merge state fails closed. Default false (gate off).
AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE="${AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE:-false}"
# HTML comment marker always includes the approved head SHA, e.g.
# <!-- obs-aw-automerge:armed sha=0123…abcdef -->

automerge_armed_marker_line() {
  local sha="${1:?head sha required}"
  if [[ ! "${sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_armed_marker_line: expected 40-hex sha, got: ${sha}" >&2
    return 1
  fi
  printf '<!-- obs-aw-automerge:armed sha=%s -->' "${sha}"
}

# True when REST merge failed because required checks are still pending (retry later).
automerge_merge_error_is_pending_checks() {
  local msg="${1:-}"
  printf '%s' "${msg}" | grep -qiE \
    'required status check|[[:space:]]pending[[:space:]]|awaiting status|status checks? (are |have )?not|Must be green before merging'
}

# True when REST merge failed because required reviews / CODEOWNERS are not satisfied
# (retry later when Automerge intentionally skipped Vault bypass).
automerge_merge_error_is_review_required() {
  local msg="${1:-}"
  printf '%s' "${msg}" | grep -qiE \
    'review required|required reviewing|at least [[:digit:]]+ approving review|approving review is required|codeowner|code owner|waiting on code owner|changes requested'
}

# True when REST merge reported the PR was already merged (not merely closed).
automerge_merge_error_is_already_merged_message() {
  local msg="${1:-}"
  printf '%s' "${msg}" | grep -qiE 'already been merged'
}

# Effective trigger labels for live merge opt-in (merge-ready always included).
automerge_effective_trigger_labels_json() {
  local raw="${AUTOMERGE_TRIGGER_LABELS_JSON:-}"
  # Must initialize under `set -u`: an empty policy env leaves `parsed` unset.
  local parsed=""
  if [[ -n "${raw}" ]]; then
    parsed="$(printf '%s' "${raw}" | jq -c \
      --arg merge "${AUTOMERGE_MERGE_READY_LABEL}" \
      'if type == "array" then
         ([.[] | select(type == "string" and . != "")] + [$merge]) | unique
       else
         [$merge]
       end' 2>/dev/null)" || parsed=""
  fi
  if [[ -z "${parsed}" ]]; then
    printf '["%s"]\n' "${AUTOMERGE_MERGE_READY_LABEL}"
    return 0
  fi
  printf '%s\n' "${parsed}"
}

# Effective trusted label appliers. Defaults to Vault-only when the env is
# unset, empty, null, or []. Consumer extras in AUTOMERGE_LABEL_ACTORS_JSON are
# unioned with the Vault bot (never drops Vault).
automerge_effective_label_actors_json() {
  local raw="${AUTOMERGE_LABEL_ACTORS_JSON:-}"
  local vault="${AUTOMERGE_DEFAULT_TRUSTED_LABEL_ACTOR}"
  local parsed=""
  if [[ -z "${raw}" || "${raw}" == 'null' ]]; then
    jq -cn --arg vault "${vault}" '[$vault]'
    return 0
  fi
  parsed="$(printf '%s' "${raw}" | jq -c \
    --arg vault "${vault}" \
    'if type == "array" then
       ([.[] | select(type == "string" and . != "")] + [$vault]) | unique
     else
       [$vault]
     end' 2>/dev/null)" || parsed=""
  if [[ -z "${parsed}" ]]; then
    # Fail closed to Vault-only when jq cannot parse the env payload.
    jq -cn --arg vault "${vault}" '[$vault]'
    return 0
  fi
  printf '%s\n' "${parsed}"
}

# Normalize GraphQL app/<slug> logins to <slug>[bot] (jq helper fragment).
# shellcheck disable=SC2016
_AUTOMERGE_JQ_NORM_LOGIN='def norm:
  if type != "string" then ""
  elif test("^app/"; "i") then (sub("^app/"; "") + "[bot]")
  else . end;'

# True when AUTOMERGE_ALLOWED_DAYS_JSON is empty/unset (unrestricted) or contains
# today's UTC weekday (lowercase English name). Exit 0 allowed; 2 disallowed.
automerge_utc_weekday_allowed() {
  local raw="${AUTOMERGE_ALLOWED_DAYS_JSON:-}"
  local today
  local allowed
  today="${AUTOMERGE_DISCOVER_UTC_WEEKDAY:-$(date -u +%A | tr '[:upper:]' '[:lower:]')}"
  if [[ -z "${raw}" || "${raw}" == '[]' || "${raw}" == 'null' ]]; then
    return 0
  fi
  allowed="$(printf '%s' "${raw}" | jq -c '
    if type == "array" then
      [.[] | select(type == "string") | ascii_downcase]
    else
      []
    end' 2>/dev/null)" || allowed='[]'
  if [[ "$(printf '%s' "${allowed}" | jq 'length')" -eq 0 ]]; then
    return 0
  fi
  if printf '%s' "${allowed}" | jq -e --arg day "${today}" 'index($day) != null' >/dev/null; then
    return 0
  fi
  echo "UTC weekday '${today}' is not in allowed-days-of-week (${allowed})." >&2
  return 2
}

# When wait-for-enabled-automerge is on, require GitHub Enable auto-merge on the PR.
# Exit 0 — gate off or auto_merge present; 2 — auto_merge null (soft-defer);
# 1 — invalid flag or API/parse error (fail closed).
automerge_github_auto_merge_enabled() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local wait_flag="${AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE:-false}"
  local auto_merge

  case "${wait_flag}" in
    '' | 0 | false | FALSE | False | no | NO)
      return 0
      ;;
    1 | true | TRUE | True | yes | YES) ;;
    *)
      echo "Invalid AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE='${wait_flag}' (expected true/false)." >&2
      return 1
      ;;
  esac

  auto_merge="$(gh api "repos/${repo}/pulls/${pr_number}" --jq '.auto_merge')" || {
    echo "Could not read GitHub auto_merge state on ${repo}#${pr_number}; failing closed." >&2
    return 1
  }
  if [[ -z "${auto_merge}" || "${auto_merge}" == 'null' ]]; then
    echo "GitHub Enable auto-merge is off on ${repo}#${pr_number}; arm for deferred retry." >&2
    return 2
  fi
  return 0
}

# Live trigger-label check (any effective policy trigger label).
# Always require that at least one present trigger label was last applied by a
# trusted actor (issue timeline). Default trust is Vault-only; see
# automerge_effective_label_actors_json.
# Exit 0 — at least one present and trusted; 2 — confirmed absent or untrusted;
# 1 — API/parse error (not an opt-out).
automerge_pr_has_merge_ready_label() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local labels_json
  local triggers_json
  local actors_json
  local present
  local trusted
  labels_json="$(gh api "repos/${repo}/pulls/${pr_number}" --jq '[.labels[].name]')" || {
    echo "Failed to list labels for ${repo}#${pr_number}." >&2
    return 1
  }
  triggers_json="$(automerge_effective_trigger_labels_json)"
  # Bind each trigger before piping into $labels — otherwise `|` rebinds `.` to the
  # labels array and `index(.)` matches the array itself (false positive).
  present="$(jq -rn --argjson labels "${labels_json}" --argjson triggers "${triggers_json}" \
    'if ($labels | type) != "array" or ($triggers | type) != "array" then
       error("expected label arrays")
     elif any($triggers[]; . as $t | ($labels | index($t) != null)) then "true"
     else "false"
     end')" || {
    echo "Failed to parse labels for ${repo}#${pr_number}." >&2
    return 1
  }
  if [[ "${present}" != "true" ]]; then
    return 2
  fi

  actors_json="$(automerge_effective_label_actors_json)"

  local timeline_pages=""
  local timeline_rc=0
  set +e
  timeline_pages="$(
    gh api --paginate \
      -H "Accept: application/vnd.github+json" \
      "repos/${repo}/issues/${pr_number}/timeline" \
      --jq '.'
  )"
  timeline_rc=$?
  set -e
  if [[ "${timeline_rc}" -ne 0 ]]; then
    echo "Failed to read label timeline for ${repo}#${pr_number}." >&2
    return 1
  fi
  # Feed the timeline through stdin — --argjson can exceed ARG_MAX on long PRs.
  trusted="$(
    printf '%s\n' "${timeline_pages}" | jq -s 'add // []' | jq -rn \
      --argjson triggers "${triggers_json}" \
      --argjson actors "${actors_json}" \
      "${_AUTOMERGE_JQ_NORM_LOGIN}"'
      input as $timeline |
      if ($timeline | type) != "array" or ($triggers | type) != "array" or ($actors | type) != "array" then
        error("expected timeline/trigger/actor arrays")
      else
        (reduce $timeline[] as $e ({};
          if ($e.event == "labeled" or $e.event == "unlabeled")
             and (($e.label.name | type) == "string") then
            .[$e.label.name] =
              (if $e.event == "unlabeled" then null else (($e.actor.login // "") | norm) end)
          else . end
        )) as $appliers
        | any(
            $triggers[];
            . as $t
            | ($appliers[$t] != null)
              and ($appliers[$t] != "")
              and (($actors | index($appliers[$t])) != null)
          )
      end
      '
  )" || {
    echo "Failed to parse label timeline for ${repo}#${pr_number}." >&2
    return 1
  }
  if [[ "${trusted}" == "true" ]]; then
    return 0
  fi
  echo "No trusted trigger-label applier on ${repo}#${pr_number}." >&2
  return 2
}

# Re-resolve merge method from live PR fields + AUTOMERGE_POLICY_JSON.
# Prefers live resolution so a trigger-label added during approve can still select
# history-preserving merge on an unchanged head. Falls back to hint when policy
# JSON or the resolve CLI is unavailable.
# Env: AUTOMERGE_POLICY_JSON (normalized), optional AUTOMERGE_RESOLVE_MERGE_METHOD_CLI
# (absolute path; default: sibling resolve_merge_method_cli.py via PYTHONPATH=scripts).
# Prints the method on stdout; exit 0 on success, non-zero on resolve failure.
automerge_resolve_live_merge_method() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local author_hint="${3:-}"
  local hint_method="${4:-squash}"
  local pr_json
  local labels_json
  local base_branch
  local head_branch
  local pr_title
  local pr_author
  local cli
  local scripts_root
  local resolved

  if [[ -z "${AUTOMERGE_POLICY_JSON:-}" ]]; then
    printf '%s\n' "${hint_method}"
    return 0
  fi

  pr_json="$(gh pr view "${pr_number}" --repo "${repo}" \
    --json title,baseRefName,headRefName,author,labels)" || return 1
  base_branch="$(printf '%s' "${pr_json}" | jq -r '.baseRefName // ""')"
  head_branch="$(printf '%s' "${pr_json}" | jq -r '.headRefName // ""')"
  pr_title="$(printf '%s' "${pr_json}" | jq -r '.title // ""')"
  # gh pr view may return GraphQL app/<slug>; policy authors use REST …[bot].
  pr_author="$(printf '%s' "${pr_json}" | jq -r \
    "${_AUTOMERGE_JQ_NORM_LOGIN} (.author.login // \"\") | norm")"
  if [[ -z "${pr_author}" ]]; then
    pr_author="$(printf '%s' "${author_hint}" | jq -rR \
      "${_AUTOMERGE_JQ_NORM_LOGIN} . | norm")"
  fi
  labels_json="$(printf '%s' "${pr_json}" | jq -c '[.labels[].name]')"

  if [[ -n "${AUTOMERGE_RESOLVE_MERGE_METHOD_CLI:-}" ]]; then
    cli="${AUTOMERGE_RESOLVE_MERGE_METHOD_CLI}"
  else
    scripts_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    cli="${scripts_root}/scripts/resolve_merge_method_cli.py"
  fi
  if [[ ! -f "${cli}" ]]; then
    echo "merge-method resolve CLI missing (${cli}); using hint '${hint_method}'." >&2
    printf '%s\n' "${hint_method}"
    return 0
  fi

  resolved="$(
    AUTOMERGE_POLICY_JSON="${AUTOMERGE_POLICY_JSON}" \
      BASE_BRANCH="${base_branch}" \
      HEAD_BRANCH="${head_branch}" \
      PR_TITLE="${pr_title}" \
      PR_AUTHOR="${pr_author}" \
      LABEL_NAMES_JSON="${labels_json}" \
      PYTHONPATH="$(dirname "${cli}")${PYTHONPATH:+:${PYTHONPATH}}" \
      python3 "${cli}"
  )" || return 1
  resolved="$(printf '%s' "${resolved}" | tr -d '[:space:]')"
  case "${resolved}" in
    squash|merge|rebase)
      if [[ "${resolved}" != "${hint_method}" ]]; then
        echo "Re-resolved merge method '${resolved}' from live PR (verify hint was '${hint_method}')." >&2
      fi
      printf '%s\n' "${resolved}"
      return 0
      ;;
    *)
      echo "Invalid live merge method '${resolved}'." >&2
      return 1
      ;;
  esac
}

# Merge via REST bound to expected_sha (fail closed if live head differs).
# Optional 5th arg / AUTOMERGE_MERGE_METHOD: squash|merge|rebase hint (default squash).
# When AUTOMERGE_POLICY_JSON is set, re-resolves the method from live matcher inputs
# immediately before the REST merge (label/title/branch changes during approve apply).
# Prints MERGE_RESULT=merged|not_ready|merge_failed|skipped on stdout for workflow wiring.
# Exit 0 when the result is classified (including merge_failed / not_ready / skipped);
# exit 1 on head drift, label lookup errors, approval verify failures, invalid method,
# or non-open non-MERGED. Does not fall back to another merge method when GitHub rejects.
# Requires automerge_require_pr_head_sha and automerge_assert_pr_has_approved_review
# from assert_automerge_approved_review.sh.
automerge_squash_merge_at_sha() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local expected_sha="${3:?expected sha required}"
  local author_login="${4:?author login required}"
  local merge_method_hint="${5:-${AUTOMERGE_MERGE_METHOD:-squash}}"
  local merge_method="${merge_method_hint}"
  local merge_out
  local pr_state
  local label_rc
  local day_rc
  local auto_merge_rc
  local assert_out
  local assert_rc
  local resolve_rc

  case "${merge_method_hint}" in
    squash|merge|rebase) ;;
    *)
      echo "MERGE_RESULT=merge_failed"
      echo "Invalid merge method '${merge_method_hint}' (expected squash, merge, or rebase); failing closed." >&2
      return 1
      ;;
  esac

  if ! automerge_require_pr_head_sha "${repo}" "${pr_number}" "${expected_sha}"; then
    echo "MERGE_RESULT=merge_failed"
    return 1
  fi

  # Re-check live opt-in: maintainers may remove trigger labels after verify/approve.
  label_rc=0
  automerge_pr_has_merge_ready_label "${repo}" "${pr_number}" || label_rc=$?
  if [[ "${label_rc}" -eq 2 ]]; then
    echo "MERGE_RESULT=skipped"
    echo "Missing automerge trigger label on ${repo}#${pr_number}; skipping merge." >&2
    return 0
  fi
  if [[ "${label_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not verify automerge trigger labels on ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi

  # Revalidate approval before weekday deferral: a dismissed review must fail closed
  # even on a blocked day (do not arm / soft-defer without APPROVED).
  set +e
  assert_out="$(automerge_assert_pr_has_approved_review \
    "${repo}" "${pr_number}" "${author_login}" "${expected_sha}" 2>&1)"
  assert_rc=$?
  set -e
  printf '%s\n' "${assert_out}"
  if [[ "${assert_rc}" -eq 2 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Approval no longer present for head ${expected_sha} on ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi
  if [[ "${assert_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not revalidate APPROVED review for ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi

  # Required external logins (opt-in): missing → soft-defer; rejected → fail closed.
  set +e
  req_out="$(automerge_assert_required_approval_logins \
    "${repo}" "${pr_number}" "${expected_sha}" 2>&1)"
  req_rc=$?
  set -e
  printf '%s\n' "${req_out}"
  if [[ "${req_rc}" -eq 2 ]]; then
    echo "MERGE_RESULT=not_ready"
    echo "Required external approval still missing on ${repo}#${pr_number}; arm for deferred retry." >&2
    return 0
  fi
  if [[ "${req_rc}" -eq 3 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Required external reviewer rejected the head on ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi
  if [[ "${req_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not revalidate required external approvals for ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi

  # Re-check UTC weekday immediately before merge (approve may have run earlier).
  day_rc=0
  automerge_utc_weekday_allowed || day_rc=$?
  if [[ "${day_rc}" -eq 2 ]]; then
    echo "MERGE_RESULT=not_ready"
    echo "UTC weekday policy deferred merge on ${repo}#${pr_number}; arm for deferred retry." >&2
    return 0
  fi
  if [[ "${day_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not evaluate allowed-days-of-week on ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi

  # Optional wait-for-enabled-automerge: soft-defer until GitHub Enable auto-merge is on.
  auto_merge_rc=0
  automerge_github_auto_merge_enabled "${repo}" "${pr_number}" || auto_merge_rc=$?
  if [[ "${auto_merge_rc}" -eq 2 ]]; then
    echo "MERGE_RESULT=not_ready"
    echo "wait-for-enabled-automerge deferred merge on ${repo}#${pr_number}; arm for deferred retry." >&2
    return 0
  fi
  if [[ "${auto_merge_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not evaluate wait-for-enabled-automerge on ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi

  # Live merge-method resolve (after label/approval gates; before REST merge).
  resolve_rc=0
  merge_method="$(automerge_resolve_live_merge_method \
    "${repo}" "${pr_number}" "${author_login}" "${merge_method_hint}")" || resolve_rc=$?
  if [[ "${resolve_rc}" -ne 0 ]]; then
    echo "MERGE_RESULT=merge_failed"
    echo "Could not re-resolve merge method for ${repo}#${pr_number}; failing closed." >&2
    return 1
  fi
  case "${merge_method}" in
    squash|merge|rebase) ;;
    *)
      echo "MERGE_RESULT=merge_failed"
      echo "Invalid merge method '${merge_method}' after live resolve; failing closed." >&2
      return 1
      ;;
  esac

  if merge_out="$(gh api --method PUT "repos/${repo}/pulls/${pr_number}/merge" \
    -f merge_method="${merge_method}" \
    -f sha="${expected_sha}" 2>&1)"; then
    echo "MERGE_RESULT=merged"
    echo "Merged via REST API (${merge_method}) at ${expected_sha}."
    return 0
  fi

  echo "REST merge error: ${merge_out}" >&2
  if automerge_merge_error_is_already_merged_message "${merge_out}"; then
    echo "MERGE_RESULT=merged"
    return 0
  fi
  if printf '%s' "${merge_out}" | grep -qiE 'pull request is not open'; then
    pr_state="$(gh pr view "${pr_number}" --repo "${repo}" --json state -q .state)"
    if [[ "${pr_state}" == "MERGED" ]]; then
      echo "MERGE_RESULT=merged"
      return 0
    fi
    echo "MERGE_RESULT=merge_failed"
    echo "PR not open and not MERGED (state=${pr_state}); failing." >&2
    return 1
  fi
  if automerge_merge_error_is_pending_checks "${merge_out}"; then
    echo "MERGE_RESULT=not_ready"
    echo "REST merge blocked by pending checks."
    return 0
  fi
  if automerge_merge_error_is_review_required "${merge_out}"; then
    echo "MERGE_RESULT=not_ready"
    echo "REST merge blocked by required reviews / CODEOWNERS (no Vault bypass for this PR)."
    return 0
  fi
  echo "MERGE_RESULT=merge_failed"
  echo "REST merge failed with a non-retryable error." >&2
  return 0
}

# List issue comments as JSON (paginated). Fails closed on API errors.
automerge_list_issue_comments() {
  local repo="${1:?}"
  local pr_number="${2:?}"
  gh api "repos/${repo}/issues/${pr_number}/comments" --paginate
}

# True when comments_json contains a trusted-bot armed marker for this exact head SHA.
# Trusted authors: github-actions[bot] (GITHUB_TOKEN) and the Vault app used for fork
# arm writes under CODEOWNERS enforcement (must not accept arbitrary commenters).
automerge_comments_armed_for_sha() {
  local comments_json="${1:?}"
  local head_sha="${2:?}"
  local match
  match="$(printf '%s' "${comments_json}" | jq -r \
    --arg bot "${AUTOMERGE_ARMED_BOT}" \
    --arg vault "${AUTOMERGE_DEFAULT_TRUSTED_LABEL_ACTOR}" \
    --arg sha "${head_sha}" \
    '[.[]
      | select(.user.login == $bot or .user.login == $vault)
      | ((.body // "")
          | capture("<!-- obs-aw-automerge:armed sha=(?<s>[0-9a-f]{40}) -->")? // empty
        )
      | .s
      | select(. == $sha)
     ] | first // empty')"
  [[ -n "${match}" ]]
}

# Find a trusted-bot armed comment id for this exact head SHA. Empty if none.
# Never returns a marker for a different SHA (avoids stale concurrent arms clobbering the current head).
automerge_find_bot_armed_comment_id_from_json() {
  local comments_json="${1:?}"
  local head_sha="${2:?}"
  printf '%s' "${comments_json}" | jq -r \
    --arg bot "${AUTOMERGE_ARMED_BOT}" \
    --arg vault "${AUTOMERGE_DEFAULT_TRUSTED_LABEL_ACTOR}" \
    --arg sha "${head_sha}" \
    '[.[]
      | select(.user.login == $bot or .user.login == $vault)
      | select(
          ((.body // "")
            | capture("<!-- obs-aw-automerge:armed sha=(?<s>[0-9a-f]{40}) -->")? // empty
          ).s == $sha
        )
      | .id
     ] | first // empty'
}

# Submit an APPROVE review for head_sha as the current GH_TOKEN identity when a
# non-author APPROVED review is not already present for that head. Used by the
# frequent-schedule fork completion path (OIDC/Vault available; PR-path forks
# cannot mint). Returns 0 on success, 1 on API/arg failure.
automerge_ensure_non_author_approve() {
  local repo="${1:?repo required}"
  local pr_number="${2:?pr number required}"
  local author_login="${3:?author login required}"
  local head_sha="${4:?head sha required}"
  local reviews_json
  local assert_script
  assert_script="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/assert_automerge_approved_review.sh"
  # shellcheck source=assert_automerge_approved_review.sh
  # shellcheck disable=SC1091
  source "${assert_script}"

  if [[ ! "${head_sha}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "automerge_ensure_non_author_approve: expected 40-hex sha, got: ${head_sha}" >&2
    return 1
  fi

  reviews_json="$(gh api --paginate "repos/${repo}/pulls/${pr_number}/reviews")" || {
    echo "Failed to list reviews for ${repo}#${pr_number}." >&2
    return 1
  }
  if automerge_reviews_have_non_author_approval "${reviews_json}" "${author_login}" "${head_sha}"; then
    echo "PR #${pr_number}: non-author APPROVED already present for ${head_sha}"
    return 0
  fi

  if gh api --method POST "repos/${repo}/pulls/${pr_number}/reviews" \
    -f event=APPROVE \
    -f commit_id="${head_sha}" \
    -f body="Automerge schedule lane: approved after trusted validate (fork completion)." \
    >/dev/null; then
    echo "PR #${pr_number}: submitted APPROVE for ${head_sha}"
    return 0
  fi
  echo "PR #${pr_number}: failed to submit APPROVE for ${head_sha}" >&2
  return 1
}

# Upsert a bot-owned armed comment bound to head_sha. Sets armed=true on GITHUB_OUTPUT when set.
# Updates only a marker for this SHA; creates a new comment when none exists (leaves other SHAs alone).
# Optional 5th arg: shared-token-policy (non-empty => Vault-app bypass wording).
automerge_upsert_armed_comment() {
  local repo="${1:?}"
  local pr_number="${2:?}"
  local head_sha="${3:?}"
  local run_url="${4:-}"
  local token_policy="${5:-}"
  local marker
  marker="$(automerge_armed_marker_line "${head_sha}")"
  local retry_blurb
  if [[ -n "${token_policy}" ]]; then
    retry_blurb="This run stays successful. Deferred automerge on the frequent schedule (about every 15 minutes) will retry the merge as the Vault app (CODEOWNERS bypass via classic \`pull_request_bypassers\`) once GitHub reports all required checks green."
  else
    retry_blurb="This run stays successful. Deferred automerge on the frequent schedule (about every 15 minutes) will retry the merge with the workflow token. Configure a non-empty \`shared-token-policy\` when CODEOWNERS bypass via a Vault app is required."
  fi
  local body
  body="$(printf '%s\n\n%s\n\n%s\n\n%s' \
    "${marker}" \
    "Automerge did not merge yet because this pull request is **not ready** (required status checks still pending, and/or today is outside \`allowed-days-of-week\` in consumer policy)." \
    "${retry_blurb}" \
    "Armed by workflow run: ${run_url} (head \`${head_sha}\`)")"
  local comments_json
  comments_json="$(automerge_list_issue_comments "${repo}" "${pr_number}")" || return 1
  local comment_id
  comment_id="$(automerge_find_bot_armed_comment_id_from_json "${comments_json}" "${head_sha}")"
  if [[ -n "${comment_id}" ]]; then
    gh api --method PATCH "repos/${repo}/issues/comments/${comment_id}" -f body="${body}" >/dev/null
  else
    gh pr comment "${pr_number}" --repo "${repo}" --body "${body}"
  fi
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    echo "armed=true" >>"${GITHUB_OUTPUT}"
  fi
}
