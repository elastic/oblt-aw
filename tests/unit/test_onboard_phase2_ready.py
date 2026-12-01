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

"""Tests for scripts/onboard_phase2_ready.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "onboard_phase2_ready.py"
SPEC = importlib.util.spec_from_file_location("onboard_phase2_ready", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

_SELECTOR = "            spec.implementation.spec.repository: elastic/example-repo\n"
_AWAITING = "oblt-aw/onboard/awaiting-catalog"
_ONBOARD = "oblt-aw/onboard/repository"


def _labels(*names: str) -> list[dict[str, str]]:
    return [{"name": name} for name in names]


def _write_all_policies(catalog: Path) -> None:
    policies = catalog / "resources/github-token-policies"
    policies.mkdir(parents=True, exist_ok=True)
    for name in (
        "token-policy-oblt-aw-onboard-repository.yaml",
        "token-policy-oblt-aw-sync-control-plane-dashboard-obs.yaml",
        "token-policy-oblt-aw-distribute-client-workflow-obs.yaml",
        "token-policy-observability-github-settings-obs.yaml",
    ):
        (policies / name).write_text(
            "spec:\n  implementation:\n    kind: TokenPolicy\n" + _SELECTOR,
            encoding="utf-8",
        )


def test_check_phase2_box_checks_unchecked_line() -> None:
    body = "- [ ] **Phase 2 — Remaining PRs**\n"
    updated, changed = mod.check_phase2_box(body)
    assert changed is True
    assert "- [x] **Phase 2" in updated


def test_process_issue_skips_without_awaiting_label(tmp_path: Path) -> None:
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {
            "number": 12,
            "body": "### Repository\nelastic/example-repo\n",
            "labels": _labels(_ONBOARD),
        },
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=True,
    )
    assert woke is False
    assert "awaiting-catalog" in status


def test_process_issue_skips_hold_label(tmp_path: Path) -> None:
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {
            "number": 12,
            "body": "### Repository\nelastic/example-repo\n",
            "labels": _labels(_ONBOARD, _AWAITING, "oblt-aw/onboard/hold"),
        },
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=True,
    )
    assert woke is False
    assert "hold" in status


def test_process_issue_dry_run_when_catalog_ready(tmp_path: Path) -> None:
    _write_all_policies(tmp_path)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 99, "body": body, "labels": _labels(_ONBOARD, _AWAITING)},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=True,
    )
    assert woke is True
    assert "dry-run would" in status
    assert "elastic/example-repo" in status


def test_process_issue_skips_legacy_body_without_phase2_checkbox(
    tmp_path: Path,
) -> None:
    _write_all_policies(tmp_path)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
    )
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 3, "body": body, "labels": _labels(_ONBOARD, _AWAITING)},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=True,
    )
    assert woke is False
    assert "legacy/malformed" in status


def test_process_issue_rolls_back_when_dispatch_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    calls: list[tuple[str, str]] = []

    def fake_api(
        _token: str,
        endpoint: str,
        *,
        method: str = "GET",
        raw_fields: dict[str, str] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> object:
        del raw_fields
        calls.append((method, endpoint))
        if endpoint.endswith("/dispatches"):
            raise RuntimeError("dispatch failed")
        if method == "PATCH" and json_body is not None:
            return {"body": json_body.get("body")}
        if endpoint.endswith("/comments"):
            return {"id": 1}
        return {}

    monkeypatch.setattr(mod, "gh_api", fake_api)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {
            "number": 44,
            "body": body,
            "labels": _labels(_ONBOARD, _AWAITING),
        },
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=False,
    )
    assert woke is False
    assert "rolled back" in status
    patch_bodies = [c for c in calls if c[0] == "PATCH" and c[1].endswith("/issues/44")]
    assert len(patch_bodies) >= 2


def test_process_issue_skips_when_catalog_incomplete(tmp_path: Path) -> None:
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 7, "body": body, "labels": _labels(_ONBOARD, _AWAITING)},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=True,
    )
    assert woke is False
    assert "catalog not ready" in status


def test_process_issue_disarms_when_phase2_already_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    removed: list[str] = []

    def fake_remove(_token: str, _repo: str, number: int, label: str) -> bool:
        removed.append(f"{number}:{label}")
        return True

    monkeypatch.setattr(mod, "remove_label", fake_remove)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 2 — Remaining PRs**\n"
    )
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 8, "body": body, "labels": _labels(_ONBOARD, _AWAITING)},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-phase2",
        dry_run=False,
    )
    assert woke is False
    assert "disarmed" in status
    assert removed == [f"8:{_AWAITING}"]
