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

"""Route an onboard issue event to the org-specific agentic lock."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse

from onboard_org_suffix import onboard_dispatch_type
from onboard_parse_issue_fields import parse_onboard_fields
from onboard_phase2_labels import dispatch_event, gh_api, label_names

# Match thin lock ``on.bots`` plus the Actions runner that posts the dispatch.
_TRUSTED_ACTORS = frozenset(
    {
        "elastic-vault-github-plugin-prod[bot]",
        "github-actions[bot]",
    }
)
_ALLOWED_PERMISSIONS = frozenset({"admin", "maintain", "write"})


def _fetch_issue(
    token: str, repo_full: str, issue_number: int
) -> dict[str, object] | None:
    try:
        result = gh_api(token, f"repos/{repo_full}/issues/{issue_number}")
    except RuntimeError as exc:
        if "404" in str(exc):
            return None
        raise
    if not isinstance(result, dict) or "pull_request" in result:
        return None
    return result


def actor_may_dispatch(token: str, repo_full: str, actor: str) -> bool:
    """Return True when *actor* may wake onboard (write+ or trusted bot)."""
    name = actor.strip()
    if not name:
        return False
    if name in _TRUSTED_ACTORS:
        return True
    encoded = urllib.parse.quote(name, safe="")
    try:
        result = gh_api(token, f"repos/{repo_full}/collaborators/{encoded}/permission")
    except RuntimeError as exc:
        err = str(exc)
        if "404" in err or "403" in err:
            return False
        raise
    if not isinstance(result, dict):
        return False
    permission = result.get("permission")
    return isinstance(permission, str) and permission in _ALLOWED_PERMISSIONS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Dispatch oblt-aw-onboard-<suffix> for an onboard issue"
    )
    parser.add_argument("--repo", required=True, help="owner/name of elastic/oblt-aw")
    parser.add_argument("--issue-number", required=True, type=int)
    parser.add_argument(
        "--actor",
        required=True,
        help="github.actor that labeled or edited the issue",
    )
    args = parser.parse_args(argv)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        print("GH_TOKEN or GITHUB_TOKEN required", file=sys.stderr)
        return 1
    if not actor_may_dispatch(token, args.repo, args.actor):
        print(
            f"#{args.issue_number}: refuse dispatch for actor={args.actor!r} "
            "(need write/maintain/admin or a trusted bot)",
            file=sys.stderr,
        )
        return 1
    issue = _fetch_issue(token, args.repo, args.issue_number)
    if issue is None:
        print(f"issue #{args.issue_number} not found", file=sys.stderr)
        return 1
    if "oblt-aw/onboard/repository" not in label_names(issue):
        print(f"#{args.issue_number}: skip (missing onboard label)")
        return 0
    body = str(issue.get("body") or "")
    fields = parse_onboard_fields(body)
    org_key = str(fields.get("org_key") or "")
    event_type = onboard_dispatch_type(org_key)
    if not event_type:
        print(
            f"#{args.issue_number}: cannot route org_key={org_key!r}",
            file=sys.stderr,
        )
        return 1
    # 👀 so the requester sees pickup even though the agent is dispatch-only.
    try:
        gh_api(
            token,
            f"repos/{args.repo}/issues/{args.issue_number}/reactions",
            method="POST",
            json_body={"content": "eyes"},
        )
    except RuntimeError as exc:
        # Duplicate reaction is fine.
        if "422" not in str(exc):
            raise
    dispatch_event(token, args.repo, event_type, args.issue_number)
    print(f"#{args.issue_number}: dispatched {event_type} (org_key={org_key})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
