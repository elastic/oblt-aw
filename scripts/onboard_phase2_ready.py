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

"""Auto-start onboard Phase 2 when catalog TokenPolicy selectors are on main.

Runs from ``.github/workflows/onboard-phase2-ready.yml`` in ``elastic/oblt-aw``.
For each open onboard issue with Phase 2 unchecked (and without the hold
label), require Phase 1 selectors on catalog-info default branch, check Phase
2, then ``repository_dispatch`` so the onboard agent can Vault-poll and open
remaining PRs. Catalog merge alone is not enough; Vault readiness stays in
the onboard host gate.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from onboard_parse_issue_fields import normalize_newlines, parse_onboard_fields
from onboard_phase1_catalog_ready import missing_phase1_selectors

_ONBOARD_LABEL = "oblt-aw/onboard/repository"
_HOLD_LABEL = "oblt-aw/onboard/hold"
_PHASE2_UNCHECKED_RE = re.compile(
    r"^(\s*-\s*\[)[ ](\]\s*\*\*Phase 2)",
    re.MULTILINE | re.IGNORECASE,
)
_PHASE2_CHECKED_RE = re.compile(
    r"^\s*-\s*\[[xX]\]\s*\*\*Phase 2",
    re.MULTILINE | re.IGNORECASE,
)
_DEFAULT_DISPATCH = "oblt-aw-onboard-phase2"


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


def _gh_env(token: str) -> dict[str, str]:
    env = os.environ.copy()
    env["GH_TOKEN"] = token
    env["GITHUB_TOKEN"] = token
    env["GITHUB_API_URL"] = "https://api.github.com"
    return env


def _gh_api(
    token: str,
    endpoint: str,
    *,
    method: str = "GET",
    raw_fields: dict[str, str] | None = None,
    json_body: dict[str, object] | None = None,
) -> object:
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
        env=_gh_env(token),
        input=stdin,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"gh api {method} {endpoint} failed ({proc.returncode}): "
            f"{proc.stderr.strip()}"
        )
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


def list_open_onboard_issues(token: str, repo_full: str) -> list[dict[str, object]]:
    """Return open issues with the onboard label (paginated)."""
    issues: list[dict[str, object]] = []
    page = 1
    while True:
        result = _gh_api(
            token,
            f"repos/{repo_full}/issues",
            raw_fields={
                "state": "open",
                "labels": _ONBOARD_LABEL,
                "per_page": "100",
                "page": str(page),
            },
        )
        if not isinstance(result, list) or not result:
            break
        for item in result:
            if not isinstance(item, dict):
                continue
            # GitHub includes PRs in /issues; skip those.
            if "pull_request" in item:
                continue
            issues.append(item)
        if len(result) < 100:
            break
        page += 1
    return issues


def dispatch_phase2(
    token: str, repo_full: str, issue_number: int, event_type: str
) -> None:
    """Wake onboard via repository_dispatch (App-safe vs issues edited)."""
    aw_context = json.dumps(
        {
            "event_type": "issues",
            "item_type": "issue",
            "item_number": issue_number,
        }
    )
    _gh_api(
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


def process_issue(
    token: str,
    repo_full: str,
    issue: dict[str, object],
    *,
    catalog_root: Path,
    event_type: str,
    dry_run: bool,
) -> tuple[str, bool]:
    """Evaluate one issue. Return ``(status, started_phase2)``."""
    number = issue.get("number")
    if not isinstance(number, int):
        return "skip: missing issue number", False
    names = label_names(issue)
    if _HOLD_LABEL in names:
        return f"#{number}: skip hold label {_HOLD_LABEL}", False
    body = str(issue.get("body") or "")
    fields = parse_onboard_fields(body)
    if int(fields["phase2_checked"]) == 1:
        return f"#{number}: Phase 2 already checked", False
    repository = str(fields["repository"])
    org_key = str(fields["org_key"])
    if not repository or not org_key:
        return f"#{number}: skip incomplete Repository/Organization key", False
    missing = missing_phase1_selectors(catalog_root, org_key, repository)
    if missing:
        return (
            (
                f"#{number}: catalog not ready for {repository} "
                f"(missing: {', '.join(missing)})"
            ),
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
                f"dispatch for {repository}"
            ),
            True,
        )
    checked_body = new_body if changed else body
    if changed:
        _gh_api(
            token,
            f"repos/{repo_full}/issues/{number}",
            method="PATCH",
            json_body={"body": new_body},
        )
    try:
        if changed:
            comment = (
                "Phase 1 TokenPolicy selectors are on catalog-info default branch "
                f"for `{repository}`. Checking **Phase 2 — Remaining PRs** and "
                "dispatching onboard. The onboard host still remints the "
                "**onboard agent** TokenPolicy until that mint can access the "
                "consumer (or aborts and unchecks Phase 2)."
            )
            _gh_api(
                token,
                f"repos/{repo_full}/issues/{number}/comments",
                method="POST",
                json_body={"body": comment},
            )
        dispatch_phase2(token, repo_full, number, event_type)
    except RuntimeError as exc:
        if changed:
            rolled = uncheck_phase2_box(checked_body)
            _gh_api(
                token,
                f"repos/{repo_full}/issues/{number}",
                method="PATCH",
                json_body={"body": rolled},
            )
        return (
            f"#{number}: rolled back Phase 2 after delivery failure ({exc})",
            False,
        )
    action = "checked+dispatched" if changed else "dispatched"
    return f"#{number}: {action} for {repository}", True


def main(argv: list[str] | None = None) -> int:
    del argv  # env-driven CLI for Actions
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("::error::GH_TOKEN is required", file=sys.stderr)
        return 1
    repo_full = os.environ.get("OBLT_AW_REPO", "elastic/oblt-aw")
    catalog_root = Path(os.environ.get("CATALOG_ROOT", "repos/catalog-info"))
    event_type = os.environ.get("DISPATCH_EVENT_TYPE", _DEFAULT_DISPATCH)
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() in {"1", "true", "yes"}
    if not catalog_root.is_dir():
        print(f"::error::Catalog root missing: {catalog_root}", file=sys.stderr)
        return 1

    issues = list_open_onboard_issues(token, repo_full)
    if not issues:
        print("No open onboard issues")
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
        except (RuntimeError, ValueError, TypeError, KeyError) as exc:
            number = issue.get("number", "?")
            status = f"#{number}: skip error ({exc})"
            woke = False
            print(f"::warning::{status}", file=sys.stderr)
        print(status)
        if woke:
            started += 1
    print(
        f"Processed {len(issues)} open onboard issue(s); started Phase 2 for {started}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
