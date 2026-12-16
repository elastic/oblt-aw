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

"""Unit tests for pr-risk-classifier author / fork authz helpers."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "obs"))

from pr_risk_classifier_authz import (
    is_pr_risk_author_allowed,
    is_pr_risk_fork_allowed,
)

BOTS = ["dependabot[bot]", "github-actions[bot]"]


def test_control_plane_bot_always_allowed() -> None:
    assert is_pr_risk_author_allowed(
        login="dependabot[bot]",
        author_association="NONE",
        control_plane_authors=BOTS,
        authors_policy={"mode": "allow-list", "allow-list": []},
    )


def test_allow_list_appends_consumer_authors() -> None:
    policy = {"mode": "allow-list", "allow-list": ["rockdaboot"]}
    assert is_pr_risk_author_allowed(
        login="rockdaboot",
        author_association="MEMBER",
        control_plane_authors=BOTS,
        authors_policy=policy,
    )
    assert not is_pr_risk_author_allowed(
        login="stranger",
        author_association="MEMBER",
        control_plane_authors=BOTS,
        authors_policy=policy,
    )


def test_author_association_mode() -> None:
    policy = {
        "mode": "author-association",
        "author-associations": ["MEMBER", "OWNER"],
    }
    assert is_pr_risk_author_allowed(
        login="human",
        author_association="MEMBER",
        control_plane_authors=BOTS,
        authors_policy=policy,
    )
    assert not is_pr_risk_author_allowed(
        login="human",
        author_association="CONTRIBUTOR",
        control_plane_authors=BOTS,
        authors_policy=policy,
    )


def test_forks_disabled_requires_same_repo() -> None:
    policy = {"mode": "disabled", "author-associations": []}
    assert is_pr_risk_fork_allowed(
        same_repo=True, author_association="MEMBER", forks_policy=policy
    )
    assert not is_pr_risk_fork_allowed(
        same_repo=False, author_association="MEMBER", forks_policy=policy
    )


def test_forks_author_association() -> None:
    policy = {"mode": "author-association", "author-associations": ["MEMBER"]}
    assert is_pr_risk_fork_allowed(
        same_repo=False, author_association="MEMBER", forks_policy=policy
    )
    assert not is_pr_risk_fork_allowed(
        same_repo=False, author_association="CONTRIBUTOR", forks_policy=policy
    )
