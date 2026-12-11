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

"""Tests for scripts/onboard_route_issue.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "onboard_route_issue.py"
SPEC = importlib.util.spec_from_file_location("onboard_route_issue", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def test_trusted_bot_may_dispatch_without_api() -> None:
    assert mod.actor_may_dispatch("tok", "elastic/oblt-aw", "github-actions[bot]")
    assert mod.actor_may_dispatch(
        "tok", "elastic/oblt-aw", "elastic-vault-github-plugin-prod[bot]"
    )


def test_write_permission_allows_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_api(_token: str, endpoint: str, **_kwargs: Any) -> dict[str, str]:
        assert "collaborators/alice/permission" in endpoint
        return {"permission": "write"}

    monkeypatch.setattr(mod, "gh_api", fake_api)
    assert mod.actor_may_dispatch("tok", "elastic/oblt-aw", "alice")


def test_read_permission_refuses_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "gh_api", lambda *_a, **_k: {"permission": "read"})
    assert not mod.actor_may_dispatch("tok", "elastic/oblt-aw", "bob")


def test_missing_collaborator_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_token: str, _endpoint: str, **_kwargs: Any) -> dict[str, str]:
        raise RuntimeError("gh api GET failed (1): HTTP 404")

    monkeypatch.setattr(mod, "gh_api", boom)
    assert not mod.actor_may_dispatch("tok", "elastic/oblt-aw", "nobody")


def test_main_refuses_untrusted_actor(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GH_TOKEN", "tok")
    monkeypatch.setattr(mod, "actor_may_dispatch", lambda *_a, **_k: False)
    rc = mod.main(
        [
            "--repo",
            "elastic/oblt-aw",
            "--issue-number",
            "1",
            "--actor",
            "stranger",
        ]
    )
    assert rc == 1
    assert "refuse dispatch" in capsys.readouterr().err


def test_main_dispatches_when_allowed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[str, str]] = []

    monkeypatch.setenv("GH_TOKEN", "tok")
    monkeypatch.setattr(mod, "actor_may_dispatch", lambda *_a, **_k: True)
    monkeypatch.setattr(
        mod,
        "_fetch_issue",
        lambda *_a, **_k: {
            "number": 9,
            "body": (
                "### Repository\n\nelastic/example-repo\n\n"
                "### Organization key\n\nobs\n\n"
                "- [x] **Phase 1 — Catalog**\n"
            ),
            "labels": [{"name": "oblt-aw/onboard/repository"}],
        },
    )

    def fake_api(_token: str, endpoint: str, **kwargs: Any) -> dict[str, object]:
        calls.append((str(kwargs.get("method", "GET")), endpoint))
        return {}

    monkeypatch.setattr(mod, "gh_api", fake_api)
    monkeypatch.setattr(
        mod,
        "dispatch_event",
        lambda token, repo, event, number: calls.append(
            ("DISPATCH", f"{event}:{number}")
        ),
    )
    rc = mod.main(
        [
            "--repo",
            "elastic/oblt-aw",
            "--issue-number",
            "9",
            "--actor",
            "alice",
        ]
    )
    assert rc == 0
    assert ("DISPATCH", "oblt-aw-onboard-obs:9") in calls
    assert "dispatched oblt-aw-onboard-obs" in capsys.readouterr().out
