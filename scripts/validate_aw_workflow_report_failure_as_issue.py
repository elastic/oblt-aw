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

"""
Validate org route callers set report-failure-as-issue: false on gh-aw locks.

Applies to discovered ``<org-key>-aw-*`` route reusables (not only obs). Locks
that do not expose the workflow_call input are listed in
LOCKS_WITHOUT_REPORT_FAILURE_INPUT and skipped.
"""

from __future__ import annotations

import pathlib
import re
import sys

from validate_aw_workflow_prelude import list_subject_workflows, route_pattern

# Basename of the lock / reusable workflow (no path, no @ref).
LOCKS_WITHOUT_REPORT_FAILURE_INPUT: frozenset[str] = frozenset(
    {
        # In-repo locks: failure reporting baked via obs-defaults; no caller input.
        "gh-aw-agent-suggestions.lock.yml",
        "gh-aw-autoapprove.lock.yml",
        "gh-aw-create-pr-from-issue.lock.yml",
        "gh-aw-dependency-review.lock.yml",
        "gh-aw-docs-patrol.lock.yml",
        "gh-aw-estc-pr-buildkite-detective.lock.yml",
        "gh-aw-issue-fixer.lock.yml",
        "gh-aw-log-searching-agent.lock.yml",
        "gh-aw-pr-actions-detective.lock.yml",
        "gh-aw-pr-risk-classifier.lock.yml",
        "gh-aw-repo-scheduled.lock.yml",
    }
)

# Docs-actions locks share basenames with elastic/ai-github-actions; exempt only
# when the uses: ref is under elastic/docs-actions/.
DOCS_ACTIONS_LOCKS_WITHOUT_REPORT_FAILURE_INPUT: frozenset[str] = frozenset(
    {
        "gh-aw-docs-review.lock.yml",
        "gh-aw-issue-scope.lock.yml",
        "gh-aw-issue-triage.lock.yml",
    }
)
DOCS_ACTIONS_USES_PREFIX = "elastic/docs-actions/"

# In-repo locks whose basenames are shared with elastic/ai-github-actions; exempt
# only when the uses: ref points at this repository (upstream calls still need
# report-failure-as-issue: false).
IN_REPO_SHARED_BASENAME_LOCKS_WITHOUT_REPORT_FAILURE_INPUT: frozenset[str] = frozenset(
    {
        "gh-aw-duplicate-issue-detector.lock.yml",
        "gh-aw-issue-fixer-unrestricted.lock.yml",
        "gh-aw-issue-triage.lock.yml",
        "gh-aw-mention-in-issue.lock.yml",
    }
)
IN_REPO_USES_PREFIXES: tuple[str, ...] = (
    "./.github/workflows/",
    "elastic/oblt-aw/.github/workflows/",
)

GH_AW_USES_LINE = re.compile(
    r"^\s+uses:\s*(?P<ref>\S+/gh-aw-[A-Za-z0-9-]+(?:\.lock)?\.ya?ml)(?:@\S+)?\s*$",
    re.MULTILINE,
)
REPORT_FAILURE_FALSE = re.compile(
    r"^\s+report-failure-as-issue:\s*false\s*(?:#.*)?$",
    re.MULTILINE,
)


def _lock_basename(uses_ref: str) -> str:
    return uses_ref.rsplit("/", 1)[-1]


def _lock_exempt_from_report_failure(uses_ref: str) -> bool:
    basename = _lock_basename(uses_ref)
    if basename in LOCKS_WITHOUT_REPORT_FAILURE_INPUT:
        return True
    if (
        basename in IN_REPO_SHARED_BASENAME_LOCKS_WITHOUT_REPORT_FAILURE_INPUT
        and uses_ref.startswith(IN_REPO_USES_PREFIXES)
    ):
        return True
    return (
        basename in DOCS_ACTIONS_LOCKS_WITHOUT_REPORT_FAILURE_INPUT
        and DOCS_ACTIONS_USES_PREFIX in uses_ref
    )


def _job_blocks(text: str) -> list[tuple[str, str]]:
    """Return (job_id, job_body) for each top-level job under ``jobs:``."""
    lines = text.splitlines()
    jobs_idx = next(
        (i for i, line in enumerate(lines) if line.startswith("jobs:")), None
    )
    if jobs_idx is None:
        return []

    blocks: list[tuple[str, str]] = []
    i = jobs_idx + 1
    while i < len(lines):
        line = lines[i]
        if not line.startswith("  ") or line.startswith("   "):
            if line.strip() == "" or line.startswith("#"):
                i += 1
                continue
            break
        match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if not match:
            i += 1
            continue
        job_id = match.group(1)
        start = i + 1
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if re.match(r"^  [A-Za-z0-9_-]+:\s*$", nxt):
                break
            if nxt and not nxt.startswith(" ") and not nxt.startswith("#"):
                break
            i += 1
        blocks.append((job_id, "\n".join(lines[start:i])))
    return blocks


def validate_workflow(path: pathlib.Path, route_re: re.Pattern[str]) -> list[str]:
    if not route_re.match(path.name):
        return []

    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    for job_id, body in _job_blocks(text):
        uses_match = None
        for line in body.splitlines():
            uses_match = GH_AW_USES_LINE.match(line)
            if uses_match:
                break
        if uses_match is None:
            continue

        uses_ref = uses_match.group("ref")
        basename = _lock_basename(uses_ref)
        if _lock_exempt_from_report_failure(uses_ref):
            continue

        if not REPORT_FAILURE_FALSE.search(body):
            errors.append(
                f"{path}: job `{job_id}` calls `{basename}` without "
                "`report-failure-as-issue: false` (required to suppress [aw] "
                "failure meta-issues; intentional create_issue findings are unchanged)"
            )

    return errors


def main() -> int:
    errors: list[str] = []
    route_re = route_pattern()
    subjects = [p for p in list_subject_workflows() if route_re.match(p.name)]
    if not subjects:
        print("No <org>-aw-* route workflows found to validate.", file=sys.stderr)
        return 1

    for path in subjects:
        errors.extend(validate_workflow(path, route_re))

    if errors:
        print("report-failure-as-issue enforcement failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    checked = sum(
        1
        for path in subjects
        if GH_AW_USES_LINE.search(path.read_text(encoding="utf-8"))
    )
    print(
        f"Validated {len(subjects)} <org>-aw-* route workflow(s); "
        f"{checked} invoke gh-aw-* with report-failure-as-issue: false "
        "(or an exempt lock without that input)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
