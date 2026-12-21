"""
Unit tests for scripts/evaluate_activation_requirements.py
"""

from __future__ import annotations

import pathlib
import sys

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

import evaluate_activation_requirements as ear


class TestMissingRequiredSecrets:
    def test_returns_absent_in_required_order(self) -> None:
        missing = ear.missing_required_secrets(
            ("A", "B", "C"),
            {"B", "D"},
        )
        assert missing == ("A", "C")

    def test_all_present(self) -> None:
        assert ear.missing_required_secrets(("A",), {"A"}) == ()


class TestEvaluateRequiredSecrets:
    def test_ok_when_present(self) -> None:
        result = ear.evaluate_required_secrets(
            compound_id="obs:estc-pr-buildkite-detective",
            required_secrets=("BUILDKITE_LOGS_API_TOKEN",),
            present_secrets={"BUILDKITE_LOGS_API_TOKEN"},
        )
        assert result.ok
        assert result.missing_secrets == ()

    def test_fails_when_missing(self) -> None:
        result = ear.evaluate_required_secrets(
            compound_id="obs:estc-pr-buildkite-detective",
            required_secrets=("BUILDKITE_LOGS_API_TOKEN",),
            present_secrets=set(),
        )
        assert not result.ok
        assert result.missing_secrets == ("BUILDKITE_LOGS_API_TOKEN",)


class TestUncheckCompoundIdInBody:
    def test_unchecks_parent_marker(self) -> None:
        before = (
            "- [x] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> PR Buildkite\n"
            "- [x] <!-- oblt-aw:obs:automerge --> Automerge\n"
        )
        after = ear.uncheck_compound_id_in_body(
            before, "obs:estc-pr-buildkite-detective"
        )
        assert (
            "- [ ] <!-- oblt-aw:obs:estc-pr-buildkite-detective --> PR Buildkite\n"
            in after
        )
        assert "- [x] <!-- oblt-aw:obs:automerge --> Automerge\n" in after

    def test_noop_when_already_unchecked(self) -> None:
        body = "- [ ] <!-- oblt-aw:obs:automerge --> Automerge\n"
        assert ear.uncheck_compound_id_in_body(body, "obs:automerge") == body

    def test_unchecks_subfeature(self) -> None:
        body = "  - [x] <!-- oblt-aw:obs:automerge:github-actions --> GA\n"
        after = ear.uncheck_compound_id_in_body(body, "obs:automerge:github-actions")
        assert "- [ ] <!-- oblt-aw:obs:automerge:github-actions -->" in after


class TestFormatRequirementsFailureComment:
    def test_complete_with_reason_and_requirements_source(self) -> None:
        body = ear.format_requirements_failure_comment(
            when="2026-07-28T12:00:00Z",
            who="alice",
            compound_id="obs:estc-pr-buildkite-detective",
            missing_secrets=("BUILDKITE_LOGS_API_TOKEN",),
            entry_id="e1",
        )
        assert "source=requirements" in body
        assert "status=complete" in body
        assert "`BUILDKITE_LOGS_API_TOKEN`" in body
        assert "unchecked automatically" in body
        assert "@alice" in body


class TestPresentSecretsFromEnviron:
    def test_non_empty_counts_as_present(self) -> None:
        present = ear.present_secrets_from_environ(
            ("BUILDKITE_LOGS_API_TOKEN", "OTHER"),
            {"BUILDKITE_LOGS_API_TOKEN": "tok", "OTHER": "  "},
        )
        assert present == {"BUILDKITE_LOGS_API_TOKEN"}

    def test_missing_env_is_absent(self) -> None:
        present = ear.present_secrets_from_environ(
            ("BUILDKITE_LOGS_API_TOKEN",),
            {},
        )
        assert present == set()
