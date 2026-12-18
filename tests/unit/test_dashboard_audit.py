"""
Unit tests for scripts/dashboard_audit.py

Pure-logic coverage for checkbox diffs, comment formatting, marker parsing,
bot-actor detection, and activation-requirements fail-closed handling.
Network / gh CLI paths are mocked where exercised.
"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any
from unittest.mock import MagicMock, patch

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

import dashboard_audit as da


class TestDiffCheckboxStates:
    def test_detects_activation_and_deactivation(self) -> None:
        before = {"obs:automerge": True, "obs:autodoc": False}
        after = {"obs:automerge": False, "obs:autodoc": True}
        deltas = da.diff_checkbox_states(before, after)
        assert {(d.compound_id, d.direction) for d in deltas} == {
            ("obs:automerge", "disabled"),
            ("obs:autodoc", "enabled"),
        }

    def test_ignores_unchanged(self) -> None:
        state = {"obs:automerge": True, "docs:ai-menu": False}
        assert da.diff_checkbox_states(state, state) == []

    def test_new_enabled_row_is_activation(self) -> None:
        deltas = da.diff_checkbox_states({}, {"obs:automerge": True})
        assert len(deltas) == 1
        assert deltas[0].is_activation

    def test_new_unchecked_row_ignored(self) -> None:
        assert da.diff_checkbox_states({}, {"obs:automerge": False}) == []

    def test_removed_enabled_row_is_deactivation(self) -> None:
        deltas = da.diff_checkbox_states({"obs:automerge": True}, {})
        assert len(deltas) == 1
        assert deltas[0].is_deactivation

    def test_removed_unchecked_row_ignored(self) -> None:
        assert da.diff_checkbox_states({"obs:automerge": False}, {}) == []

    def test_subfeature_compound_ids(self) -> None:
        before = {"obs:automerge:github-actions": True}
        after = {"obs:automerge:github-actions": False}
        deltas = da.diff_checkbox_states(before, after)
        assert deltas[0].compound_id == "obs:automerge:github-actions"
        assert deltas[0].is_deactivation


class TestDiffDashboardBodies:
    def test_parses_markers_and_diffs(self) -> None:
        before = """
- [x] <!-- oblt-aw:obs:automerge --> Automerge
- [ ] <!-- oblt-aw:docs:ai-menu --> AI Menu
"""
        after = """
- [ ] <!-- oblt-aw:obs:automerge --> Automerge
- [x] <!-- oblt-aw:docs:ai-menu --> AI Menu
"""
        deltas = da.diff_dashboard_bodies(before, after)
        by_id = {d.compound_id: d for d in deltas}
        assert by_id["obs:automerge"].is_deactivation
        assert by_id["docs:ai-menu"].is_activation


class TestCommentFormatting:
    def test_activation_has_no_team_mention(self) -> None:
        delta = da.CheckboxDelta("obs:automerge", False, True)
        body = da.format_activation_comment(
            when="2026-07-28T12:00:00Z",
            who="alice",
            delta=delta,
            entry_id="e1",
        )
        assert "aw:dashboard-audit:status=complete" in body
        assert "`obs:automerge` — enabled" in body
        assert "@alice" in body
        assert da.AUDIT_TEAM_MENTION not in body

    def test_deactivation_awaiting_mentions_team(self) -> None:
        delta = da.CheckboxDelta("obs:automerge", True, False)
        body = da.format_deactivation_comment(
            when="2026-07-28T12:00:00Z",
            who="bob",
            delta=delta,
            entry_id="e2",
        )
        assert "status=awaiting-reason" in body
        assert "awaiting" in body.lower()
        assert da.AUDIT_TEAM_MENTION in body

    def test_deactivation_with_reason_is_complete(self) -> None:
        delta = da.CheckboxDelta("obs:automerge", True, False)
        body = da.format_deactivation_comment(
            when="2026-07-28T12:00:00Z",
            who="bob",
            delta=delta,
            entry_id="e2",
            reason="too noisy",
        )
        assert "status=complete" in body
        assert "too noisy" in body
        assert da.AUDIT_TEAM_MENTION in body

    def test_sync_batch_comment(self) -> None:
        deltas = [
            da.CheckboxDelta("obs:automerge", True, False),
            da.CheckboxDelta("docs:ai-menu", False, True),
        ]
        body = da.format_sync_batch_comment(
            when="2026-07-28T12:00:00Z",
            who="oblt-aw-sync",
            deltas=deltas,
            reason="force-sync-defaults",
            entry_id="batch-1",
        )
        assert "source=sync" in body
        assert "force-sync-defaults" in body
        assert "`obs:automerge`" in body
        assert "`docs:ai-menu`" in body
        assert da.AUDIT_TEAM_MENTION not in body


class TestParseAuditMarker:
    def test_parses_marker(self) -> None:
        body = da.format_deactivation_comment(
            when="t",
            who="u",
            delta=da.CheckboxDelta("obs:autodoc", True, False),
            entry_id="abc-123",
        )
        meta = da.parse_audit_marker(body)
        assert meta == {
            "status": "awaiting-reason",
            "entry_id": "abc-123",
            "compound_id": "obs:autodoc",
            "source": "user",
        }

    def test_returns_none_without_marker(self) -> None:
        assert da.parse_audit_marker("just a comment") is None


class TestIsBotActor:
    def test_bot_type(self) -> None:
        assert da.is_bot_actor("anything", sender_type="Bot")

    def test_bot_suffix(self) -> None:
        assert da.is_bot_actor("my-app[bot]")

    def test_human(self) -> None:
        assert not da.is_bot_actor("fr4nc1sc0-r4m0n", sender_type="User")


class TestFindAwaitingComment:
    def test_single_awaiting(self) -> None:
        body = da.format_deactivation_comment(
            when="t",
            who="u",
            delta=da.CheckboxDelta("obs:automerge", True, False),
            entry_id="e1",
        )
        comments = [{"id": 1, "body": body}]
        assert da._find_awaiting_comment(comments, "because flaky") is comments[0]

    def test_matches_compound_id_when_multiple(self) -> None:
        a = da.format_deactivation_comment(
            when="t",
            who="u",
            delta=da.CheckboxDelta("obs:automerge", True, False),
            entry_id="e1",
        )
        b = da.format_deactivation_comment(
            when="t",
            who="u",
            delta=da.CheckboxDelta("obs:autodoc", True, False),
            entry_id="e2",
        )
        comments = [{"id": 1, "body": a}, {"id": 2, "body": b}]
        found = da._find_awaiting_comment(comments, "disable obs:autodoc for now")
        assert found is not None
        assert found["id"] == 2


class TestPostUserCheckboxAuditsRequirements:
    def _write_config(self, tmp_path: pathlib.Path) -> pathlib.Path:
        common = tmp_path / "common"
        common.mkdir()
        (common / "services.json").write_text(
            json.dumps(
                {
                    "services": [
                        {
                            "id": "estc-pr-buildkite-detective",
                            "name": "ESTC",
                            "inner_workflows": [
                                "obs-aw-estc-pr-buildkite-detective.yml"
                            ],
                            "activation_requirements": {
                                "required_secrets": ["BUILDKITE_LOGS_API_TOKEN"]
                            },
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        org = tmp_path / "obs"
        org.mkdir()
        (org / "workflow-registry.json").write_text(
            json.dumps(
                {
                    "include_common": ["estc-pr-buildkite-detective"],
                    "workflows": [],
                }
            ),
            encoding="utf-8",
        )
        (org / "active-repositories.json").write_text(
            json.dumps({"repositories": []}), encoding="utf-8"
        )
        return tmp_path

    def test_blocks_activation_and_unchecks(self, tmp_path: pathlib.Path) -> None:
        config_dir = self._write_config(tmp_path)
        before = "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        after = "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        comments: list[str] = []
        bodies: list[str] = []
        call_order: list[str] = []

        def fake_create(
            owner: str, repo: str, issue_number: int, token: str, body: str
        ) -> dict[str, Any]:
            call_order.append("comment")
            comments.append(body)
            return {"id": 1}

        def fake_update(
            owner: str, repo: str, issue_number: int, token: str, body: str
        ) -> dict[str, Any]:
            call_order.append("update")
            bodies.append(body)
            return {"id": 1}

        with (
            patch.object(da, "create_issue_comment", side_effect=fake_create),
            patch.object(da, "update_issue_body", side_effect=fake_update),
            patch.object(da, "get_issue_body", return_value=after),
            patch.object(
                da,
                "present_secrets_from_environ",
                return_value=set(),
            ),
        ):
            posted = da.post_user_checkbox_audits(
                owner="o",
                repo="r",
                issue_number=7,
                token="t",
                before_body=before,
                after_body=after,
                actor="alice",
                when="2026-07-28T12:00:00Z",
                config_dir=config_dir,
            )

        assert posted == 1
        assert len(comments) == 1
        assert "source=requirements" in comments[0]
        assert "`BUILDKITE_LOGS_API_TOKEN`" in comments[0]
        assert len(bodies) == 1
        assert "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective -->" in bodies[0]
        assert call_order == ["update", "comment"]

    def test_preserves_intervening_checkbox_edit(self, tmp_path: pathlib.Path) -> None:
        config_dir = self._write_config(tmp_path)
        before = (
            "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
            "- [x] <!-- oblt-aw:obs:automerge --> Automerge\n"
        )
        after = (
            "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
            "- [x] <!-- oblt-aw:obs:automerge --> Automerge\n"
        )
        latest = (
            "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
            "- [ ] <!-- oblt-aw:obs:automerge --> Automerge\n"
        )
        bodies: list[str] = []

        def fake_update(
            owner: str, repo: str, issue_number: int, token: str, body: str
        ) -> dict[str, Any]:
            bodies.append(body)
            return {"id": 1}

        with (
            patch.object(da, "create_issue_comment", return_value={"id": 1}),
            patch.object(da, "update_issue_body", side_effect=fake_update),
            patch.object(da, "get_issue_body", return_value=latest),
            patch.object(da, "present_secrets_from_environ", return_value=set()),
        ):
            da.post_user_checkbox_audits(
                owner="o",
                repo="r",
                issue_number=7,
                token="t",
                before_body=before,
                after_body=after,
                actor="alice",
                when="2026-07-28T12:00:00Z",
                config_dir=config_dir,
            )

        assert len(bodies) == 1
        assert "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective -->" in bodies[0]
        assert "- [ ] <!-- oblt-aw:obs:automerge --> Automerge" in bodies[0]

    def test_unchecks_even_when_comment_post_fails(
        self, tmp_path: pathlib.Path
    ) -> None:
        config_dir = self._write_config(tmp_path)
        before = "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        after = "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        bodies: list[str] = []

        def fake_update(
            owner: str, repo: str, issue_number: int, token: str, body: str
        ) -> dict[str, Any]:
            bodies.append(body)
            return {"id": 1}

        with (
            patch.object(
                da,
                "create_issue_comment",
                side_effect=RuntimeError("comment failed"),
            ),
            patch.object(da, "update_issue_body", side_effect=fake_update),
            patch.object(da, "get_issue_body", return_value=after),
            patch.object(da, "present_secrets_from_environ", return_value=set()),
        ):
            try:
                da.post_user_checkbox_audits(
                    owner="o",
                    repo="r",
                    issue_number=7,
                    token="t",
                    before_body=before,
                    after_body=after,
                    actor="alice",
                    when="2026-07-28T12:00:00Z",
                    config_dir=config_dir,
                )
            except RuntimeError as exc:
                assert "comment failed" in str(exc)
            else:
                raise AssertionError("expected comment failure")

        assert len(bodies) == 1
        assert "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective -->" in bodies[0]

    def test_allows_activation_when_secret_present(
        self, tmp_path: pathlib.Path
    ) -> None:
        config_dir = self._write_config(tmp_path)
        before = "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        after = "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> ESTC\n"
        comments: list[str] = []

        def fake_create(
            owner: str, repo: str, issue_number: int, token: str, body: str
        ) -> dict[str, Any]:
            comments.append(body)
            return {"id": 2}

        with (
            patch.object(da, "create_issue_comment", side_effect=fake_create),
            patch.object(da, "update_issue_body", MagicMock()) as update_body,
            patch.object(da, "get_issue_body", MagicMock()) as get_body,
            patch.object(
                da,
                "present_secrets_from_environ",
                return_value={"BUILDKITE_LOGS_API_TOKEN"},
            ),
        ):
            posted = da.post_user_checkbox_audits(
                owner="o",
                repo="r",
                issue_number=7,
                token="t",
                before_body=before,
                after_body=after,
                actor="alice",
                when="2026-07-28T12:00:00Z",
                config_dir=config_dir,
            )

        assert posted == 1
        assert "source=user" in comments[0]
        assert "enabled" in comments[0]
        update_body.assert_not_called()
        get_body.assert_not_called()
