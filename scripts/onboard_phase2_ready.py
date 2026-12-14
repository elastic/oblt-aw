#!/usr/bin/env python3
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

"""Auto-start onboard Phase 2 for armed catalog watchers.

Runs from ``.github/workflows/onboard-phase2-ready.yml`` in ``elastic/oblt-aw``.
Only issues labeled ``oblt-aw/onboard/awaiting-catalog`` (armed when Phase 1
opens the catalog-info PR) are considered. When org-scoped Phase 1 selectors
are on catalog-info default branch, the Phase 1 catalog PR is merged, and
Phase 2 is unchecked, check Phase 2, ``repository_dispatch`` onboard, and
remove the awaiting label. Vault readiness stays in the onboard host gate.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from onboard_org_suffix import onboard_dispatch_type
from onboard_parse_issue_fields import normalize_newlines, parse_onboard_fields
from onboard_phase1_catalog_ready import missing_phase1_selectors
from onboard_phase2_labels import (
    AWAITING_CATALOG_LABEL,
    HOLD_LABEL,
    ONBOARD_LABEL,
    GitHubAuthError,
    catalog_phase1_pr_merged,
    dispatch_event,
    gh_api,
    label_names,
    remove_label,
)

_PHASE2_UNCHECKED_RE = re.compile(
    r"^(\s*-\s*\[)[ ](\]\s*\*\*Phase 2)",
    re.MULTILINE | re.IGNORECASE,
)
_PHASE2_CHECKED_RE = re.compile(
    r"^\s*-\s*\[[xX]\]\s*\*\*Phase 2",
    re.MULTILINE | re.IGNORECASE,
)


def check_phase2_box(body: str) -> tuple[str, bool]:
    """Check the Phase 2 task-list item. Return ``(new_body, changed)``."""
    normalized = normalize_newlines(body)
    if _PHASE2_CHECKED_RE.search(normalized):
        return normalized, False
    updated, count = _PHASE2_UNCHECKED_RE.subn(r"\1x\2", normalized, count=1)
    if count != 1:
        raise ValueError("Phase 2 checkbox line not found in issue body")
    return updated, True


def uncheck_phase2_box(body: str) -> str:
    """Uncheck Phase 2 when present; return body unchanged if already unchecked."""
    normalized = normalize_newlines(body)
    updated, count = re.subn(
        r"^(\s*-\s*\[)[xX](\]\s*\*\*Phase 2)",
        r"\1 \2",
        normalized,
        count=1,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    if count != 1:
        return normalized
    return updated


def list_awaiting_catalog_issues(token: str, repo_full: str) -> list[dict[str, object]]:
    """Return open issues with the awaiting-catalog label (paginated)."""
    issues: list[dict[str, object]] = []
    page = 1
    while True:
        result = gh_api(
            token,
            f"repos/{repo_full}/issues",
            raw_fields={
                "state": "open",
                "labels": AWAITING_CATALOG_LABEL,
                "per_page": "100",
                "page": str(page),
            },
        )
        if not isinstance(result, list) or not result:
            break
        for item in result:
            if not isinstance(item, dict):
                continue
            if "pull_request" in item:
                continue
            names = label_names(item)
            if ONBOARD_LABEL not in names:
                continue
            issues.append(item)
        if len(result) < 100:
            break
        page += 1
    return issues


def fetch_issue(
    token: str, repo_full: str, issue_number: int
) -> dict[str, object] | None:
    """Fetch one issue; return None when missing or not an issue."""
    try:
        result = gh_api(token, f"repos/{repo_full}/issues/{issue_number}")
    except RuntimeError as exc:
        if "404" in str(exc):
            return None
        raise
    if not isinstance(result, dict) or "pull_request" in result:
        return None
    return result


def _rollback_phase2_checkbox(
    token: str, repo_full: str, number: int, new_body: str
) -> None:
    """Uncheck Phase 2 on the issue after a failed delivery attempt."""
    rollback_src = new_body
    rolled_issue = fetch_issue(token, repo_full, number)
    if rolled_issue is not None:
        rollback_src = str(rolled_issue.get("body") or new_body)
    rolled = uncheck_phase2_box(rollback_src)
    gh_api(
        token,
        f"repos/{repo_full}/issues/{number}",
        method="PATCH",
        json_body={"body": rolled},
    )


def _fresh_issue_for_start(
    token: str,
    repo_full: str,
    issue_number: int,
    *,
    expected_repository: str | None = None,
    expected_org_key: str | None = None,
) -> tuple[dict[str, object] | None, str | None]:
    """Re-fetch and revalidate before mutating. Return ``(issue, skip_reason)``."""
    fresh = fetch_issue(token, repo_full, issue_number)
    if fresh is None:
        return None, f"#{issue_number}: skip (issue missing or not an issue)"
    if str(fresh.get("state") or "").lower() != "open":
        return None, f"#{issue_number}: skip (issue not open)"
    names = label_names(fresh)
    if AWAITING_CATALOG_LABEL not in names:
        return None, f"#{issue_number}: skip (not labeled {AWAITING_CATALOG_LABEL})"
    if HOLD_LABEL in names:
        return None, f"#{issue_number}: skip hold label {HOLD_LABEL}"
    if ONBOARD_LABEL not in names:
        return None, f"#{issue_number}: skip missing {ONBOARD_LABEL}"
    body = str(fresh.get("body") or "")
    fields = parse_onboard_fields(body)
    repository = str(fields["repository"])
    org_key = str(fields["org_key"])
    if expected_repository is not None and repository != expected_repository:
        return (
            None,
            f"#{issue_number}: skip (repository changed since evaluation)",
        )
    if expected_org_key is not None and org_key != expected_org_key:
        return (
            None,
            f"#{issue_number}: skip (organization key changed since evaluation)",
        )
    return fresh, None


def process_issue(
    token: str,
    repo_full: str,
    issue: dict[str, object],
    *,
    catalog_root: Path,
    event_type: str | None,
    dry_run: bool,
) -> tuple[str, bool]:
    """Evaluate one armed issue. Return ``(status, started_phase2)``."""
    number = issue.get("number")
    if not isinstance(number, int):
        return "skip: missing issue number", False

    # List/snapshot payloads can lag. Re-fetch before any Phase 2 mutation.
    fresh, skip = _fresh_issue_for_start(token, repo_full, number)
    if skip is not None:
        return skip, False
    assert fresh is not None
    body = str(fresh.get("body") or "")
    fields = parse_onboard_fields(body)
    if int(fields["phase2_checked"]) == 1:
        if not dry_run:
            remove_label(token, repo_full, number, AWAITING_CATALOG_LABEL)
        return f"#{number}: Phase 2 already checked (disarmed watcher)", False
    repository = str(fields["repository"])
    org_key = str(fields["org_key"])
    if not repository or not org_key:
        return f"#{number}: skip incomplete Repository/Organization key", False
    resolved_event = event_type or onboard_dispatch_type(org_key)
    if not resolved_event:
        return f"#{number}: skip unknown Organization key {org_key!r}", False
    missing = missing_phase1_selectors(catalog_root, org_key, repository)
    if missing:
        return (
            (
                f"#{number}: catalog not ready for {repository} "
                f"(missing: {', '.join(missing)})"
            ),
            False,
        )
    merged, merge_detail = catalog_phase1_pr_merged(token, repository, number)
    if not merged:
        return (
            f"#{number}: catalog not ready for {repository} ({merge_detail})",
            False,
        )
    try:
        new_body, changed = check_phase2_box(body)
    except ValueError:
        return (
            f"#{number}: skip legacy/malformed body (no Phase 2 checkbox)",
            False,
        )
    if dry_run:
        return (
            (
                f"#{number}: dry-run would "
                f"{'check Phase 2 and ' if changed else ''}"
                f"dispatch for {repository} ({merge_detail})"
            ),
            True,
        )
    # Re-fetch again immediately before PATCH so concurrent edits are kept.
    latest, skip = _fresh_issue_for_start(
        token,
        repo_full,
        number,
        expected_repository=repository,
        expected_org_key=org_key,
    )
    if skip is not None:
        return skip, False
    assert latest is not None
    latest_body = str(latest.get("body") or "")
    latest_fields = parse_onboard_fields(latest_body)
    if int(latest_fields["phase2_checked"]) == 1:
        remove_label(token, repo_full, number, AWAITING_CATALOG_LABEL)
        return f"#{number}: Phase 2 already checked (disarmed watcher)", False
    try:
        new_body, changed = check_phase2_box(latest_body)
    except ValueError:
        return (
            f"#{number}: skip legacy/malformed body (no Phase 2 checkbox)",
            False,
        )
    if changed:
        gh_api(
            token,
            f"repos/{repo_full}/issues/{number}",
            method="PATCH",
            json_body={"body": new_body},
        )
    try:
        if changed:
            comment = (
                "Phase 1 catalog-info PR is merged and TokenPolicy selectors "
                f"(onboard-agent + org-scoped allowlists) are on catalog-info "
                f"default branch for `{repository}` ({merge_detail}). Checking "
                "**Phase 2 — Remaining PRs** and dispatching onboard. The "
                "onboard host still remints the **onboard agent** TokenPolicy "
                "until that mint can access the consumer (or aborts and "
                "unchecks Phase 2)."
            )
            gh_api(
                token,
                f"repos/{repo_full}/issues/{number}/comments",
                method="POST",
                json_body={"body": comment},
            )
        dispatch_event(token, repo_full, resolved_event, number)
        remove_label(token, repo_full, number, AWAITING_CATALOG_LABEL)
    except GitHubAuthError as exc:
        if changed:
            try:
                _rollback_phase2_checkbox(token, repo_full, number, new_body)
            except Exception as rollback_exc:
                raise GitHubAuthError(
                    f"{exc}; Phase 2 rollback also failed ({rollback_exc})"
                ) from rollback_exc
        raise
    except RuntimeError as exc:
        if changed:
            _rollback_phase2_checkbox(token, repo_full, number, new_body)
        return (
            f"#{number}: rolled back Phase 2 after delivery failure ({exc})",
            False,
        )
    action = "checked+dispatched" if changed else "dispatched"
    return f"#{number}: {action} for {repository} (disarmed watcher)", True


def main(argv: list[str] | None = None) -> int:
    del argv  # env-driven CLI for Actions
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("::error::GH_TOKEN is required", file=sys.stderr)
        return 1
    repo_full = os.environ.get("OBLT_AW_REPO", "elastic/oblt-aw")
    catalog_root = Path(os.environ.get("CATALOG_ROOT", "repos/catalog-info"))
    # Optional override; default is per-issue org suffix (oblt-aw-onboard-obs|security).
    event_type = os.environ.get("DISPATCH_EVENT_TYPE", "").strip() or None
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() in {"1", "true", "yes"}
    issue_raw = os.environ.get("ISSUE_NUMBER", "").strip()
    if not catalog_root.is_dir():
        print(f"::error::Catalog root missing: {catalog_root}", file=sys.stderr)
        return 1

    if issue_raw:
        if not issue_raw.isdigit():
            print("::error::ISSUE_NUMBER must be a positive integer", file=sys.stderr)
            return 1
        one = fetch_issue(token, repo_full, int(issue_raw))
        if one is None:
            print(f"No issue #{issue_raw}")
            return 0
        issues = [one]
    else:
        issues = list_awaiting_catalog_issues(token, repo_full)
        if not issues:
            print(f"No open issues labeled {AWAITING_CATALOG_LABEL}")
            return 0

    started = 0
    for issue in issues:
        try:
            status, woke = process_issue(
                token,
                repo_full,
                issue,
                catalog_root=catalog_root,
                event_type=event_type,
                dry_run=dry_run,
            )
        except GitHubAuthError as exc:
            number = issue.get("number", "?")
            print(
                f"::error::#{number}: fatal auth error ({exc})",
                file=sys.stderr,
            )
            return 1
        except (RuntimeError, ValueError, TypeError, KeyError) as exc:
            number = issue.get("number", "?")
            status = f"#{number}: skip error ({exc})"
            woke = False
            print(f"::warning::{status}", file=sys.stderr)
        print(status)
        if woke:
            started += 1
    print(
        f"Processed {len(issues)} awaiting-catalog issue(s); "
        f"started Phase 2 for {started}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except GitHubAuthError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    except RuntimeError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
