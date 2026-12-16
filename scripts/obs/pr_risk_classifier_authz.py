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

"""Author / fork authz helpers for obs:pr-risk-classifier (wrapper decide job)."""

from __future__ import annotations

from typing import Any


def is_pr_risk_author_allowed(
    *,
    login: str,
    author_association: str,
    control_plane_authors: list[str] | tuple[str, ...] | set[str],
    authors_policy: dict[str, Any] | None,
) -> bool:
    """
    True when the PR author may receive pr-risk-classifier.

    Control-plane bots (``allowed_pr_authors.json``) always pass. Consumer
    ``authors.allow-list`` entries are appended in allow-list mode.
    """
    normalized = (login or "").strip()
    if not normalized:
        return False
    bots = {str(name).strip() for name in control_plane_authors if str(name).strip()}
    if normalized in bots:
        return True
    policy = authors_policy if isinstance(authors_policy, dict) else {}
    mode = policy.get("mode") or "allow-list"
    if mode == "author-association":
        assoc = (author_association or "").strip().upper()
        allowed = {
            str(item).strip().upper()
            for item in (policy.get("author-associations") or [])
            if str(item).strip()
        }
        return bool(assoc) and assoc in allowed
    allow = {
        str(item).strip()
        for item in (policy.get("allow-list") or [])
        if str(item).strip()
    }
    return normalized in allow


def is_pr_risk_fork_allowed(
    *,
    same_repo: bool,
    author_association: str,
    forks_policy: dict[str, Any] | None,
) -> bool:
    """True when the PR head origin is allowed by forks policy."""
    if same_repo:
        return True
    policy = forks_policy if isinstance(forks_policy, dict) else {}
    if (policy.get("mode") or "disabled") == "disabled":
        return False
    assoc = (author_association or "").strip().upper()
    allowed = {
        str(item).strip().upper()
        for item in (policy.get("author-associations") or [])
        if str(item).strip()
    }
    return bool(assoc) and assoc in allowed
