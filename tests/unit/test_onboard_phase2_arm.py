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

"""Tests for scripts/onboard_phase2_arm.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "onboard_phase2_arm.py"
SPEC = importlib.util.spec_from_file_location("onboard_phase2_arm", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def test_arm_issue_skips_without_catalog_pr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mod, "find_open_catalog_onboard_pr", lambda *_a, **_k: None)
    status = mod.arm_issue(
        "token",
        "elastic/oblt-aw",
        9,
        "elastic/example-repo",
        watch_event="oblt-aw-onboard-watch-catalog",
        dry_run=True,
    )
    assert "skip arm" in status


def test_arm_issue_dry_run_when_pr_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        mod,
        "find_open_catalog_onboard_pr",
        lambda *_a, **_k: {
            "html_url": "https://github.com/elastic/catalog-info/pull/1",
            "number": 1,
        },
    )
    status = mod.arm_issue(
        "token",
        "elastic/oblt-aw",
        9,
        "elastic/example-repo",
        watch_event="oblt-aw-onboard-watch-catalog",
        dry_run=True,
    )
    assert "dry-run would arm" in status
    assert "catalog-info/pull/1" in status


def test_arm_issue_adds_label_dispatches_and_comments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    monkeypatch.setattr(
        mod,
        "find_open_catalog_onboard_pr",
        lambda *_a, **_k: {
            "html_url": "https://github.com/elastic/catalog-info/pull/2",
            "number": 2,
        },
    )
    monkeypatch.setattr(
        mod,
        "ensure_label",
        lambda *_a, **_k: calls.append("label") or True,
    )
    monkeypatch.setattr(
        mod,
        "dispatch_event",
        lambda *_a, **_k: calls.append("dispatch"),
    )
    monkeypatch.setattr(
        mod,
        "gh_api",
        lambda *_a, **_k: calls.append("comment") or {},
    )
    status = mod.arm_issue(
        "token",
        "elastic/oblt-aw",
        11,
        "elastic/example-repo",
        watch_event="oblt-aw-onboard-watch-catalog",
        dry_run=False,
    )
    assert "armed watcher" in status
    assert calls == ["label", "dispatch", "comment"]
