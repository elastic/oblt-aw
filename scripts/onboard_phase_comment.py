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

"""Find the sticky onboard Phase 1 / Phase 2 issue comment for upserts."""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

from onboard_phase2_labels import gh_api

# Match a single line like "## Onboarding update (Phase 1)" (ATX level flexible).
_PHASE_HEADING_LINE_RE = re.compile(
    r"(?i)^#{1,6}\s*Onboarding update\s*\(\s*Phase\s*(?P<phase>[12])\s*\)\s*$"
)

# Safe-outputs publisher for onboard sticky comments (observed on live runs).
_ONBOARD_COMMENT_AUTHOR = "elastic-vault-github-plugin-prod[bot]"

_COMMENT_ID_FILE = Path(".onboard-phase-comment-id")


def parse_phase(value: str | int) -> int:
    """Return phase ``1`` or ``2``; raise ``ValueError`` otherwise."""
    phase = int(value)
    if phase not in (1, 2):
        raise ValueError(f"phase must be 1 or 2, got {value!r}")
    return phase


def phase_from_onboarding_heading(body: str) -> int | None:
    """Return 1 or 2 when the first non-empty line is the Phase heading.

    Mid-body or fenced quotes of the heading do not count.
    """
    for line in (body or "").splitlines():
        if not line.strip():
            continue
        match = _PHASE_HEADING_LINE_RE.match(line)
        if match is None:
            return None
        return int(match.group("phase"))
    return None


def _is_onboard_publisher(user: object) -> bool:
    """True when *user* is the onboard safe-outputs Bot account."""
    return (
        isinstance(user, dict)
        and user.get("type") == "Bot"
        and user.get("login") == _ONBOARD_COMMENT_AUTHOR
    )


def find_phase_update_comment_id(
    comments: list[dict[str, Any]],
    phase: int,
) -> int | None:
    """Return the latest owned sticky id for ``## Onboarding update (Phase N)``.

    Only ``elastic-vault-github-plugin-prod[bot]`` comments whose body starts
    with the Phase heading are eligible. Other bots, humans, and quoted
    headings return ``None`` so the agent creates a new sticky.
    """
    wanted = parse_phase(phase)
    owned_ids: list[int] = []
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        raw_id = comment.get("id")
        if not isinstance(raw_id, int) or raw_id <= 0:
            continue
        body = comment.get("body")
        if not isinstance(body, str):
            continue
        if phase_from_onboarding_heading(body) != wanted:
            continue
        if not _is_onboard_publisher(comment.get("user")):
            continue
        owned_ids.append(raw_id)
    if not owned_ids:
        return None
    # API order is chronological ascending; take the latest owned match.
    return owned_ids[-1]


def list_issue_comments(
    token: str, repo_full: str, issue_number: int
) -> list[dict[str, Any]]:
    """Return all issue comments (paginated) as dicts."""
    result = gh_api(
        token,
        f"repos/{repo_full}/issues/{issue_number}/comments?per_page=100",
    )
    # ``gh api --paginate`` is not used here; page manually when Link exists.
    # For onboard issues comment volume is small; still follow next pages via
    # a simple page loop when the first page is full.
    comments: list[dict[str, Any]] = []
    if isinstance(result, list):
        comments.extend(item for item in result if isinstance(item, dict))
    page = 2
    while isinstance(result, list) and len(result) == 100:
        result = gh_api(
            token,
            f"repos/{repo_full}/issues/{issue_number}/comments?per_page=100&page={page}",
        )
        if not isinstance(result, list) or not result:
            break
        comments.extend(item for item in result if isinstance(item, dict))
        if len(result) < 100:
            break
        page += 1
    return comments


def write_outputs(comment_id: int | None, *, github_output: Path | None) -> None:
    """Write ``allows_comment_ids`` and the workspace comment-id file."""
    allows = str(comment_id) if comment_id is not None else ""
    if github_output is not None:
        with github_output.open("a", encoding="utf-8") as handle:
            handle.write(f"allows_comment_ids={allows}\n")
            if comment_id is not None:
                handle.write(f"comment_id={comment_id}\n")
            else:
                handle.write("comment_id=\n")
    if comment_id is not None:
        _COMMENT_ID_FILE.write_text(f"{comment_id}\n", encoding="utf-8")
    elif _COMMENT_ID_FILE.exists():
        _COMMENT_ID_FILE.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Resolve the sticky Onboarding update (Phase N) comment id for "
            "safe-outputs.add-comment allows-comment-ids."
        )
    )
    parser.add_argument("--repo", required=True, help="owner/name (elastic/oblt-aw)")
    parser.add_argument("--issue-number", required=True, type=int)
    parser.add_argument("--phase", required=True, help="1 or 2")
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="Append allows_comment_ids/comment_id to $GITHUB_OUTPUT",
    )
    args = parser.parse_args(argv)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("GH_TOKEN or GITHUB_TOKEN required", file=sys.stderr)
        return 1
    try:
        phase = parse_phase(args.phase)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    comments = list_issue_comments(token, args.repo, args.issue_number)
    comment_id = find_phase_update_comment_id(comments, phase)
    out_path: Path | None = None
    if args.github_output:
        raw_out = os.environ.get("GITHUB_OUTPUT")
        if not raw_out:
            print("GITHUB_OUTPUT is not set", file=sys.stderr)
            return 1
        out_path = Path(raw_out)
    write_outputs(comment_id, github_output=out_path)
    if comment_id is None:
        print(f"#{args.issue_number}: no sticky Phase {phase} comment (will create)")
    else:
        print(f"#{args.issue_number}: sticky Phase {phase} comment id={comment_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
