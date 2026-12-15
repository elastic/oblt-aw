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
from typing import Any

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
_REPO = Path(__file__).resolve().parent.parent.parent


def _labels(*names: str) -> list[dict[str, str]]:
    return [{"name": name} for name in names]


def _write_all_policies(catalog: Path, org_key: str = "obs") -> None:
    """Write Phase 1 TokenPolicy stubs for *org_key* (onboard + framework suffixes)."""
    from onboard_org_suffix import onboard_framework_suffix, onboard_org_suffix

    onboard = onboard_org_suffix(org_key)
    framework = onboard_framework_suffix(org_key)
    assert onboard is not None and framework is not None
    policies = catalog / "resources/github-token-policies"
    policies.mkdir(parents=True, exist_ok=True)
    for name in (
        f"token-policy-oblt-aw-onboard-repository-{onboard}.yaml",
        f"token-policy-oblt-aw-sync-control-plane-dashboard-{framework}.yaml",
        f"token-policy-oblt-aw-distribute-client-workflow-{framework}.yaml",
        f"token-policy-observability-github-settings-{framework}.yaml",
    ):
        (policies / name).write_text(
            "spec:\n  implementation:\n    kind: TokenPolicy\n" + _SELECTOR,
            encoding="utf-8",
        )


def _patch_catalog_merged(
    monkeypatch: pytest.MonkeyPatch,
    *,
    merged: bool = True,
    detail: str = "catalog Phase 1 PR merged (https://example.test/pr/1)",
) -> None:
    monkeypatch.setattr(
        mod,
        "catalog_phase1_pr_merged",
        lambda _token, _repo, _number: (merged, detail),
    )


def _open_issue(
    number: int,
    body: str,
    *,
    labels: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "number": number,
        "state": "open",
        "body": body,
        "labels": labels or _labels(_ONBOARD, _AWAITING),
    }


def _patch_fetch(
    monkeypatch: pytest.MonkeyPatch, issue: dict[str, Any]
) -> dict[str, Any]:
    """Keep fetch_issue returning *issue* (mutated in place by tests)."""

    def fake_fetch(
        _token: str, _repo: str, issue_number: int
    ) -> dict[str, object] | None:
        if issue_number != issue["number"]:
            return None
        return issue

    monkeypatch.setattr(mod, "fetch_issue", fake_fetch)
    return issue


def test_check_phase2_box_checks_unchecked_line() -> None:
    body = "- [ ] **Phase 2 — Remaining PRs**\n"
    updated, changed = mod.check_phase2_box(body)
    assert changed is True
    assert "- [x] **Phase 2" in updated


def test_add_comment_target_supports_repository_dispatch() -> None:
    """Sticky phase upsert needs target \"*\" plus host allows-comment-ids."""
    source = (
        _REPO / ".github/workflows/gh-aw-fragments/onboard-repository-host.md"
    ).read_text(encoding="utf-8")
    lock = (
        _REPO / ".github/workflows/gh-aw-onboard-repository-obs.lock.yml"
    ).read_text(encoding="utf-8")
    add_comment_block = source.split("add-comment:", 1)[1].split(
        "create-pull-request:", 1
    )[0]
    assert 'target: "*"' in add_comment_block
    assert "allows-comment-ids:" in add_comment_block
    assert "steps.phase-comment.outputs.allows_comment_ids" in add_comment_block
    assert "target: triggering" not in add_comment_block
    # Lock embeds safe-outputs config as a YAML-escaped JSON string.
    assert '\\"target\\":\\"*\\"' in lock
    assert "steps.phase-comment.outputs.allows_comment_ids" in lock
    assert '\\"target\\":\\"triggering\\"' not in lock


def test_process_issue_skips_without_awaiting_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    issue = _open_issue(
        12,
        "### Repository\nelastic/example-repo\n",
        labels=_labels(_ONBOARD),
    )
    _patch_fetch(monkeypatch, issue)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 12},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "awaiting-catalog" in status


def test_process_issue_skips_hold_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    issue = _open_issue(
        12,
        "### Repository\nelastic/example-repo\n",
        labels=_labels(_ONBOARD, _AWAITING, "oblt-aw/onboard/hold"),
    )
    _patch_fetch(monkeypatch, issue)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 12},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "hold" in status


def test_process_issue_dry_run_when_catalog_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    _patch_fetch(monkeypatch, _open_issue(99, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 99},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is True
    assert "dry-run would" in status
    assert "elastic/example-repo" in status


def test_process_issue_skips_legacy_body_without_phase2_checkbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
    )
    _patch_fetch(monkeypatch, _open_issue(3, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 3},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "legacy/malformed" in status


def test_process_issue_skips_when_repository_changed_before_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
        "notes\n"
    )
    issue = _open_issue(55, body)
    calls = {"n": 0}

    def fake_fetch(
        _token: str, _repo: str, issue_number: int
    ) -> dict[str, object] | None:
        del issue_number
        calls["n"] += 1
        if calls["n"] == 1:
            return dict(issue)
        changed = dict(issue)
        changed["body"] = body.replace("elastic/example-repo", "elastic/other-repo", 1)
        return changed

    monkeypatch.setattr(mod, "fetch_issue", fake_fetch)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 55},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=False,
    )
    assert woke is False
    assert "repository changed" in status


def test_process_issue_rolls_back_when_dispatch_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
        "maintainer note\n"
    )
    issue = _open_issue(44, body)
    _patch_fetch(monkeypatch, issue)
    patch_bodies: list[str] = []
    dispatch_calls: list[int] = []

    def fake_api(
        _token: str,
        endpoint: str,
        *,
        method: str = "GET",
        raw_fields: dict[str, str] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> object:
        del raw_fields
        if method == "PATCH" and json_body is not None:
            new_body = str(json_body.get("body") or "")
            issue["body"] = new_body
            patch_bodies.append(new_body)
            return {"body": new_body}
        if endpoint.endswith("/comments"):
            # Concurrent edit after check: keep checkbox, change notes.
            issue["body"] = str(issue["body"]).replace(
                "maintainer note", "maintainer note updated"
            )
            return {"id": 1}
        return {}

    def fake_dispatch(
        _token: str, _repo: str, _event_type: str, issue_number: int
    ) -> None:
        dispatch_calls.append(issue_number)
        raise RuntimeError("dispatch failed")

    monkeypatch.setattr(mod, "gh_api", fake_api)
    monkeypatch.setattr(mod, "dispatch_event", fake_dispatch)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 44},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=False,
    )
    assert woke is False
    assert "rolled back" in status
    assert dispatch_calls == [44]
    assert len(patch_bodies) >= 2
    assert "- [ ] **Phase 2" in patch_bodies[-1]
    assert "maintainer note updated" in patch_bodies[-1]


def test_process_issue_rolls_back_then_raises_on_dispatch_auth_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from onboard_phase2_labels import GitHubAuthError

    _write_all_policies(tmp_path)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
        "maintainer note\n"
    )
    issue = _open_issue(45, body)
    _patch_fetch(monkeypatch, issue)
    patch_bodies: list[str] = []

    def fake_api(
        _token: str,
        endpoint: str,
        *,
        method: str = "GET",
        raw_fields: dict[str, str] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> object:
        del raw_fields, endpoint
        if method == "PATCH" and json_body is not None:
            new_body = str(json_body.get("body") or "")
            issue["body"] = new_body
            patch_bodies.append(new_body)
            return {"body": new_body}
        return {}

    def fake_dispatch(
        _token: str, _repo: str, _event_type: str, issue_number: int
    ) -> None:
        del issue_number
        raise GitHubAuthError(
            "gh api POST repos/elastic/oblt-aw/dispatches failed (1): "
            "gh: Resource not accessible by integration (HTTP 403)"
        )

    monkeypatch.setattr(mod, "gh_api", fake_api)
    monkeypatch.setattr(mod, "dispatch_event", fake_dispatch)
    with pytest.raises(GitHubAuthError, match="HTTP 403"):
        mod.process_issue(
            "token",
            "elastic/oblt-aw",
            {"number": 45},
            catalog_root=tmp_path,
            event_type="oblt-aw-onboard-obs",
            dry_run=False,
        )
    assert len(patch_bodies) >= 2
    assert "- [x] **Phase 2" in patch_bodies[0]
    assert "- [ ] **Phase 2" in patch_bodies[-1]


def test_process_issue_skips_when_catalog_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    _patch_fetch(monkeypatch, _open_issue(7, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 7},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "catalog not ready" in status


def test_process_issue_skips_when_catalog_pr_still_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(
        monkeypatch,
        merged=False,
        detail="catalog Phase 1 PR still open (https://example.test/pr/9)",
    )
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    _patch_fetch(monkeypatch, _open_issue(21, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 21},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "catalog Phase 1 PR still open" in status


def test_process_issue_skips_when_no_merged_catalog_pr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_all_policies(tmp_path)
    _patch_catalog_merged(
        monkeypatch,
        merged=False,
        detail="no merged catalog Phase 1 PR found",
    )
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        "obs\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    _patch_fetch(monkeypatch, _open_issue(22, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 22},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=True,
    )
    assert woke is False
    assert "no merged catalog Phase 1 PR found" in status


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
    _patch_fetch(monkeypatch, _open_issue(8, body))
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 8},
        catalog_root=tmp_path,
        event_type="oblt-aw-onboard-obs",
        dry_run=False,
    )
    assert woke is False
    assert "disarmed" in status
    assert removed == [f"8:{_AWAITING}"]


@pytest.mark.parametrize(
    ("org_key", "expected_event"),
    [
        ("docs", "oblt-aw-onboard-docs"),
        ("obs", "oblt-aw-onboard-obs"),
        ("security", "oblt-aw-onboard-security"),
    ],
)
def test_process_issue_derives_event_type_from_org_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    org_key: str,
    expected_event: str,
) -> None:
    """event_type=None must dispatch the org-derived lock event before disarm."""
    _write_all_policies(tmp_path, org_key)
    _patch_catalog_merged(monkeypatch)
    body = (
        "### Repository\n"
        "elastic/example-repo\n"
        "### Organization key\n"
        f"{org_key}\n"
        "- [x] **Phase 1 — Catalog**\n"
        "- [ ] **Phase 2 — Remaining PRs**\n"
    )
    issue = _open_issue(101, body)
    _patch_fetch(monkeypatch, issue)
    dispatch_calls: list[tuple[str, int]] = []
    removed: list[str] = []

    def fake_api(
        _token: str,
        endpoint: str,
        *,
        method: str = "GET",
        raw_fields: dict[str, str] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> object:
        del raw_fields
        if method == "PATCH" and json_body is not None:
            new_body = str(json_body.get("body") or "")
            issue["body"] = new_body
            return {"body": new_body}
        if endpoint.endswith("/comments"):
            return {"id": 1}
        return {}

    def fake_dispatch(
        _token: str, _repo: str, event_type: str, issue_number: int
    ) -> None:
        dispatch_calls.append((event_type, issue_number))

    def fake_remove(_token: str, _repo: str, number: int, label: str) -> bool:
        removed.append(f"{number}:{label}")
        return True

    monkeypatch.setattr(mod, "gh_api", fake_api)
    monkeypatch.setattr(mod, "dispatch_event", fake_dispatch)
    monkeypatch.setattr(mod, "remove_label", fake_remove)
    status, woke = mod.process_issue(
        "token",
        "elastic/oblt-aw",
        {"number": 101},
        catalog_root=tmp_path,
        event_type=None,
        dry_run=False,
    )
    assert woke is True
    assert "checked+dispatched" in status
    assert "disarmed" in status
    assert dispatch_calls == [(expected_event, 101)]
    assert removed == [f"101:{_AWAITING}"]


def test_main_exits_nonzero_on_github_auth_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from onboard_phase2_labels import GitHubAuthError

    issue = _open_issue(
        2742,
        (
            "**Repository:** `elastic/example-repo`\n"
            "**Organization key:** `obs`\n"
            "- [ ] **Phase 2 — Remaining PRs**\n"
        ),
    )

    def boom(*_a: object, **_k: object) -> tuple[str, bool]:
        raise GitHubAuthError(
            "gh api GET repos/elastic/catalog-info/pulls failed (1): "
            "gh: Resource not accessible by integration (HTTP 403)"
        )

    monkeypatch.setenv("GH_TOKEN", "token")
    monkeypatch.setenv("OBLT_AW_REPO", "elastic/oblt-aw")
    monkeypatch.setenv("CATALOG_ROOT", str(tmp_path))
    monkeypatch.delenv("ISSUE_NUMBER", raising=False)
    monkeypatch.setattr(mod, "list_awaiting_catalog_issues", lambda *_a, **_k: [issue])
    monkeypatch.setattr(mod, "process_issue", boom)

    assert mod.main([]) == 1
    err = capsys.readouterr().err
    assert "fatal auth error" in err
    assert "HTTP 403" in err


def test_main_soft_skips_non_auth_runtime_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    issue = _open_issue(
        99,
        (
            "**Repository:** `elastic/example-repo`\n"
            "**Organization key:** `obs`\n"
            "- [ ] **Phase 2 — Remaining PRs**\n"
        ),
    )

    def boom(*_a: object, **_k: object) -> tuple[str, bool]:
        raise RuntimeError("transient glitch")

    monkeypatch.setenv("GH_TOKEN", "token")
    monkeypatch.setenv("OBLT_AW_REPO", "elastic/oblt-aw")
    monkeypatch.setenv("CATALOG_ROOT", str(tmp_path))
    monkeypatch.delenv("ISSUE_NUMBER", raising=False)
    monkeypatch.setattr(mod, "list_awaiting_catalog_issues", lambda *_a, **_k: [issue])
    monkeypatch.setattr(mod, "process_issue", boom)

    assert mod.main([]) == 0
    captured = capsys.readouterr()
    assert "skip error" in captured.err
    assert (
        "Processed 1 awaiting-catalog issue(s); started Phase 2 for 0" in captured.out
    )
