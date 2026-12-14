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

"""Tests for catalog Phase 1 PR merge helpers."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "onboard_phase2_labels.py"
SPEC = importlib.util.spec_from_file_location("onboard_phase2_labels", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def test_is_github_auth_error_text_detects_403() -> None:
    assert mod.is_github_auth_error_text(
        "gh: Resource not accessible by integration (HTTP 403)"
    )
    assert mod.is_github_auth_error_text("HTTP 401 Unauthorized")
    assert not mod.is_github_auth_error_text("gh api failed (1): Not Found")


def test_gh_api_raises_github_auth_error_on_403(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Proc:
        returncode = 1
        stdout = ""
        stderr = "gh: Resource not accessible by integration (HTTP 403)"

    monkeypatch.setattr(mod.subprocess, "run", lambda *_a, **_k: _Proc())
    with pytest.raises(mod.GitHubAuthError, match="HTTP 403"):
        mod.gh_api("token", "repos/elastic/catalog-info/pulls")


def test_catalog_phase1_pr_merged_propagates_auth_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(*_a: object, **_k: object) -> None:
        raise mod.GitHubAuthError(
            "gh api GET repos/elastic/catalog-info/pulls failed (1): "
            "gh: Resource not accessible by integration (HTTP 403)"
        )

    monkeypatch.setattr(mod, "find_open_catalog_onboard_pr", _boom)
    with pytest.raises(mod.GitHubAuthError, match="HTTP 403"):
        mod.catalog_phase1_pr_merged("t", "elastic/example-repo", 1)


def test_catalog_phase1_pr_merged_false_when_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mod,
        "find_open_catalog_onboard_pr",
        lambda *_a, **_k: {
            "html_url": "https://github.com/elastic/catalog-info/pull/9",
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
        },
    )
    ok, detail = mod.catalog_phase1_pr_merged("t", "elastic/example-repo", 1)
    assert ok is False
    assert "still open" in detail
    assert "pull/9" in detail


def test_catalog_phase1_pr_merged_true_when_merged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mod, "find_open_catalog_onboard_pr", lambda *_a, **_k: None)
    monkeypatch.setattr(
        mod,
        "find_merged_catalog_onboard_pr",
        lambda *_a, **_k: {
            "html_url": "https://github.com/elastic/catalog-info/pull/10",
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
        },
    )
    ok, detail = mod.catalog_phase1_pr_merged("t", "elastic/example-repo", 1)
    assert ok is True
    assert "merged" in detail
    assert "pull/10" in detail


def test_catalog_phase1_pr_merged_false_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mod, "find_open_catalog_onboard_pr", lambda *_a, **_k: None)
    monkeypatch.setattr(mod, "find_merged_catalog_onboard_pr", lambda *_a, **_k: None)
    ok, detail = mod.catalog_phase1_pr_merged("t", "elastic/example-repo", 1)
    assert ok is False
    assert "no merged catalog Phase 1 PR found" in detail


def test_pick_requires_related_issue_and_exact_repo() -> None:
    items: list[object] = [
        {
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo-extra",
            "body": "Related issue: https://github.com/elastic/oblt-aw/issues/42",
            "html_url": "https://github.com/elastic/catalog-info/pull/1",
        },
        {
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
            "body": "unrelated",
            "html_url": "https://github.com/elastic/catalog-info/pull/2",
        },
        {
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
            "body": "Related issue: https://github.com/elastic/oblt-aw/issues/42",
            "html_url": "https://github.com/elastic/catalog-info/pull/3",
        },
    ]
    picked = mod._pick_catalog_onboard_pr(items, "elastic/example-repo", 42)
    assert picked is not None
    assert picked["html_url"].endswith("/pull/3")


def test_pick_rejects_issue_number_prefix_collision() -> None:
    items: list[object] = [
        {
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
            "body": "Related issue: https://github.com/elastic/oblt-aw/issues/420",
            "html_url": "https://github.com/elastic/catalog-info/pull/4",
        },
    ]
    assert mod._pick_catalog_onboard_pr(items, "elastic/example-repo", 42) is None


def test_pick_rejects_same_issue_number_in_other_repo() -> None:
    items: list[object] = [
        {
            "title": "[oblt-aw][onboard] Add token policy for elastic/example-repo",
            "body": "Related issue: https://github.com/elastic/catalog-info/issues/42",
            "html_url": "https://github.com/elastic/catalog-info/pull/5",
        },
    ]
    assert mod._pick_catalog_onboard_pr(items, "elastic/example-repo", 42) is None


def test_title_mentions_consumer_rejects_suffix_repo() -> None:
    assert mod._title_mentions_consumer(
        "[oblt-aw][onboard] Add token policy for elastic/example-repo",
        "elastic/example-repo",
    )
    assert not mod._title_mentions_consumer(
        "[oblt-aw][onboard] Add token policy for elastic/example-repo-extra",
        "elastic/example-repo",
    )
