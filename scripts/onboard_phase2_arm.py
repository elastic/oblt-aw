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

"""Arm onboard Phase 2 watcher after Phase 1 opens a catalog-info PR.

Called from the onboard safe_outputs job (post-compile patch). Adds
``oblt-aw/onboard/awaiting-catalog`` and dispatches
``oblt-aw-onboard-watch-catalog`` so ``onboard-phase2-ready`` only polls
armed issues.
"""

from __future__ import annotations

import os
import sys

from onboard_phase2_labels import (
    AWAITING_CATALOG_LABEL,
    WATCH_DISPATCH,
    dispatch_event,
    ensure_label,
    find_open_catalog_onboard_pr,
    gh_api,
)


def arm_issue(
    token: str,
    repo_full: str,
    issue_number: int,
    consumer_repo: str,
    *,
    watch_event: str,
    dry_run: bool,
) -> str:
    """Arm one onboard issue when an open catalog onboard PR exists."""
    pr = find_open_catalog_onboard_pr(token, consumer_repo, issue_number)
    if pr is None:
        return (
            f"#{issue_number}: skip arm (no open catalog-info "
            f"[oblt-aw][onboard] PR for {consumer_repo})"
        )
    pr_url = str(pr.get("html_url") or pr.get("url") or "")
    if dry_run:
        return (
            f"#{issue_number}: dry-run would arm {AWAITING_CATALOG_LABEL} "
            f"and dispatch {watch_event} (catalog PR {pr_url})"
        )
    added = ensure_label(token, repo_full, issue_number, AWAITING_CATALOG_LABEL)
    dispatch_event(token, repo_full, watch_event, issue_number)
    if added:
        comment = (
            f"Phase 1 catalog-info PR is open ({pr_url}). "
            f"Labeled `{AWAITING_CATALOG_LABEL}` so `onboard-phase2-ready` "
            "watches this issue. After you merge that PR and org-scoped "
            "selectors are on catalog-info `main`, Phase 2 starts "
            "automatically (or check **Phase 2 — Remaining PRs** yourself)."
        )
        gh_api(
            token,
            f"repos/{repo_full}/issues/{issue_number}/comments",
            method="POST",
            json_body={"body": comment},
        )
    return (
        f"#{issue_number}: armed watcher "
        f"({'label added' if added else 'label already present'}; "
        f"dispatched {watch_event}; catalog PR {pr_url})"
    )


def main(argv: list[str] | None = None) -> int:
    del argv
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("::error::GH_TOKEN is required", file=sys.stderr)
        return 1
    repo_full = os.environ.get("OBLT_AW_REPO", "elastic/oblt-aw")
    consumer = os.environ.get("CONSUMER_REPO", "").strip()
    issue_raw = os.environ.get("ISSUE_NUMBER", "").strip()
    watch_event = os.environ.get("WATCH_EVENT_TYPE", WATCH_DISPATCH).strip()
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() in {"1", "true", "yes"}
    if not consumer:
        print("::error::CONSUMER_REPO is required", file=sys.stderr)
        return 1
    if not issue_raw.isdigit():
        print("::error::ISSUE_NUMBER must be a positive integer", file=sys.stderr)
        return 1
    issue_number = int(issue_raw)
    try:
        status = arm_issue(
            token,
            repo_full,
            issue_number,
            consumer,
            watch_event=watch_event or WATCH_DISPATCH,
            dry_run=dry_run,
        )
    except RuntimeError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
