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

"""Shared onboard Phase 2 watcher labels and issue helpers."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.parse

ONBOARD_LABEL = "oblt-aw/onboard/repository"
HOLD_LABEL = "oblt-aw/onboard/hold"
AWAITING_CATALOG_LABEL = "oblt-aw/onboard/awaiting-catalog"
WATCH_DISPATCH = "oblt-aw-onboard-watch-catalog"
# Legacy single-lock dispatch (pre per-org locks); prefer onboard_dispatch_type().
PHASE2_DISPATCH = "oblt-aw-onboard-phase2"

_RELATED_ISSUE_RE = re.compile(
    r"Related issue:\s*https://github\.com/elastic/oblt-aw/issues/(\d+)(?!\d)",
    re.IGNORECASE,
)
# owner/repo as a whole token (avoid example-repo matching example-repo-extra).
_REPO_TOKEN_RE_TMPL = r"(?<![A-Za-z0-9._-]){repo}(?![A-Za-z0-9._-])"
_AUTH_FAILURE_MARKERS = (
    "http 401",
    "http 403",
    "resource not accessible by integration",
)


class GitHubAuthError(RuntimeError):
    """GitHub API rejected the token (HTTP 401/403 or equivalent)."""


def is_github_auth_error_text(message: str) -> bool:
    """Return True when *message* indicates a GitHub auth/permission failure."""
    lowered = message.lower()
    return any(marker in lowered for marker in _AUTH_FAILURE_MARKERS)


def gh_env(token: str) -> dict[str, str]:
    """Return env for gh with the given token."""
    env = os.environ.copy()
    env["GH_TOKEN"] = token
    env["GITHUB_TOKEN"] = token
    env["GITHUB_API_URL"] = "https://api.github.com"
    return env


def gh_api(
    token: str,
    endpoint: str,
    *,
    method: str = "GET",
    raw_fields: dict[str, str] | None = None,
    json_body: dict[str, object] | None = None,
) -> object:
    """Call ``gh api`` and return parsed JSON (or empty dict)."""
    cmd = ["gh", "api", endpoint, "--method", method]
    stdin = None
    if json_body is not None:
        cmd.extend(["--input", "-"])
        stdin = json.dumps(json_body)
    elif raw_fields:
        for key, value in raw_fields.items():
            cmd.extend(["-f", f"{key}={value}"])
    proc = subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        env=gh_env(token),
        input=stdin,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip()
        message = f"gh api {method} {endpoint} failed ({proc.returncode}): {detail}"
        if is_github_auth_error_text(detail):
            raise GitHubAuthError(message)
        raise RuntimeError(message)
    if not proc.stdout.strip():
        return {}
    return json.loads(proc.stdout)


def label_names(issue: dict[str, object]) -> set[str]:
    """Return label names on an issue payload."""
    labels = issue.get("labels") or []
    if not isinstance(labels, list):
        return set()
    names: set[str] = set()
    for item in labels:
        if isinstance(item, dict):
            name = item.get("name")
            if isinstance(name, str) and name:
                names.add(name)
    return names


def ensure_label(token: str, repo_full: str, issue_number: int, label: str) -> bool:
    """Add *label* if missing. Return True when a label was added."""
    issue = gh_api(token, f"repos/{repo_full}/issues/{issue_number}")
    if not isinstance(issue, dict):
        raise TypeError(f"unexpected issue payload for #{issue_number}")
    if label in label_names(issue):
        return False
    gh_api(
        token,
        f"repos/{repo_full}/issues/{issue_number}/labels",
        method="POST",
        json_body={"labels": [label]},
    )
    return True


def remove_label(token: str, repo_full: str, issue_number: int, label: str) -> bool:
    """Remove *label* if present. Return True when a label was removed."""
    encoded = urllib.parse.quote(label, safe="")
    try:
        gh_api(
            token,
            f"repos/{repo_full}/issues/{issue_number}/labels/{encoded}",
            method="DELETE",
        )
    except RuntimeError as exc:
        if "404" in str(exc):
            return False
        raise
    return True


def _title_mentions_consumer(title: str, consumer_repo: str) -> bool:
    """Return True when *title* contains *consumer_repo* as a full token."""
    pattern = _REPO_TOKEN_RE_TMPL.format(repo=re.escape(consumer_repo))
    return re.search(pattern, title) is not None


def _body_related_to_issue(body: str, issue_number: int) -> bool:
    """Return True when *body* links this *issue_number* on elastic/oblt-aw."""
    match = _RELATED_ISSUE_RE.search(body)
    return bool(match and int(match.group(1)) == issue_number)


def _pick_catalog_onboard_pr(
    items: list[object],
    consumer_repo: str,
    issue_number: int,
) -> dict[str, object] | None:
    """Pick a ``[oblt-aw][onboard]`` catalog PR bound to *consumer_repo* + issue."""
    matches: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        if not title.startswith("[oblt-aw][onboard]"):
            continue
        if not _title_mentions_consumer(title, consumer_repo):
            continue
        body = str(item.get("body") or "")
        if not _body_related_to_issue(body, issue_number):
            continue
        matches.append(item)
    if not matches:
        return None
    return matches[0]


def find_open_catalog_onboard_pr(
    token: str, consumer_repo: str, issue_number: int
) -> dict[str, object] | None:
    """Return an open catalog-info onboard PR for *consumer_repo*, if any."""
    result = gh_api(
        token,
        "repos/elastic/catalog-info/pulls",
        raw_fields={
            "state": "open",
            "per_page": "50",
            "sort": "updated",
            "direction": "desc",
        },
    )
    if not isinstance(result, list):
        return None
    return _pick_catalog_onboard_pr(result, consumer_repo, issue_number)


def find_merged_catalog_onboard_pr(
    token: str, consumer_repo: str, issue_number: int
) -> dict[str, object] | None:
    """Return a merged catalog-info Phase 1 onboard PR for *consumer_repo*."""
    # Search is narrower than listing every closed PR on catalog-info.
    query = (
        "repo:elastic/catalog-info is:pr is:merged "
        f'"[oblt-aw][onboard]" "{consumer_repo}"'
    )
    result = gh_api(
        token,
        "search/issues",
        raw_fields={
            "q": query,
            "per_page": "20",
            "sort": "updated",
            "order": "desc",
        },
    )
    if not isinstance(result, dict):
        return None
    items = result.get("items")
    if not isinstance(items, list):
        return None
    return _pick_catalog_onboard_pr(items, consumer_repo, issue_number)


def catalog_phase1_pr_merged(
    token: str, consumer_repo: str, issue_number: int
) -> tuple[bool, str]:
    """Return whether Phase 1 catalog PR is merged, plus a status reason."""
    open_pr = find_open_catalog_onboard_pr(token, consumer_repo, issue_number)
    if open_pr is not None:
        pr_url = str(open_pr.get("html_url") or open_pr.get("url") or "")
        detail = (
            f"catalog Phase 1 PR still open ({pr_url})"
            if pr_url
            else ("catalog Phase 1 PR still open")
        )
        return False, detail
    merged = find_merged_catalog_onboard_pr(token, consumer_repo, issue_number)
    if merged is None:
        return False, "no merged catalog Phase 1 PR found"
    pr_url = str(merged.get("html_url") or merged.get("url") or "")
    detail = (
        f"catalog Phase 1 PR merged ({pr_url})"
        if pr_url
        else ("catalog Phase 1 PR merged")
    )
    return True, detail


def dispatch_event(
    token: str,
    repo_full: str,
    event_type: str,
    issue_number: int,
) -> None:
    """POST repository_dispatch with onboard issue context."""
    aw_context = json.dumps(
        {
            "event_type": "issues",
            "item_type": "issue",
            "item_number": issue_number,
        }
    )
    gh_api(
        token,
        f"repos/{repo_full}/dispatches",
        method="POST",
        json_body={
            "event_type": event_type,
            "client_payload": {
                "issue_number": issue_number,
                "aw_context": aw_context,
            },
        },
    )
