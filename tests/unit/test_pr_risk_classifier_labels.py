"""
Unit tests for deterministic pr-risk-classifier label reconcile helpers.
"""

from __future__ import annotations

import pathlib
import sys

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts" / "obs"))

from pr_risk_classifier_labels import (
    DEFAULT_ACTIONS_BOT,
    DEFAULT_VAULT_BOT,
    VERDICT_END,
    VERDICT_START,
    comment_bot_login,
    decide_label_reconcile,
    parse_verdict_block,
    select_trusted_agent_verdict,
    simulate_add_comment_sanitizer,
)

ALLOW = ["nightshift:risk-low"]
VAULT = DEFAULT_VAULT_BOT


def _verdict_body(
    *,
    risk: str = "low",
    eligible: str = "true",
    author: str = VAULT,
    highest: bool = False,
    fenced: bool = False,
    html_markers: bool = False,
) -> dict:
    marker = "<!-- obs-aw-pr-risk-classifier:highest-default -->\n" if highest else ""
    if html_markers:
        block = (
            "<!-- pr-risk-classifier:verdict -->\n"
            f"risk: {risk}\n"
            f"label_eligible: {eligible}\n"
            "reasons:\n"
            "- test\n"
            "<!-- /pr-risk-classifier:verdict -->\n"
        )
    else:
        block = (
            f"{VERDICT_START}\n"
            f"risk: {risk}\n"
            f"label_eligible: {eligible}\n"
            "reasons:\n"
            "- test\n"
            f"{VERDICT_END}\n"
        )
    if fenced:
        block = f"```text\n{block}```\n"
    body = f"{marker}{block}"
    return {"body": body, "user": {"login": author}}


class TestParseVerdictBlock:
    def test_parses_complete_block(self) -> None:
        parsed = parse_verdict_block(_verdict_body()["body"])
        assert parsed is not None
        assert parsed.risk == "low"
        assert parsed.label_eligible is True

    def test_parses_legacy_html_markers(self) -> None:
        parsed = parse_verdict_block(_verdict_body(html_markers=True)["body"])
        assert parsed is not None
        assert parsed.risk == "low"

    def test_rejects_missing_label_eligible(self) -> None:
        body = f"{VERDICT_START}\nrisk: high\n{VERDICT_END}\n"
        assert parse_verdict_block(body) is None

    def test_rejects_unbounded_risk_outside_markers(self) -> None:
        body = (
            "risk: low\n"
            "label_eligible: true\n"
            f"{VERDICT_START}\n"
            "risk: high\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_duplicate_conflicting_fields(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "risk: high\n"
            "label_eligible: true\n"
            "label_eligible: false\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_duplicate_same_value(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "risk: low\n"
            "label_eligible: true\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_unknown_risk_alongside_valid(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "risk: unknown\n"
            "label_eligible: true\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_unknown_label_eligible_alongside_valid(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "label_eligible: true\n"
            "label_eligible: unknown\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_annotated_duplicate_fields(self) -> None:
        # Trailing annotations must count as key occurrences (not ignored).
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "risk: high # auth change\n"
            "label_eligible: true\n"
            "label_eligible: false # unavailable diff\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_single_annotated_value(self) -> None:
        body = (
            f"{VERDICT_START}\nrisk: low # note\nlabel_eligible: true\n{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_conflicting_complete_blocks(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "label_eligible: true\n"
            f"{VERDICT_END}\n"
            f"{VERDICT_START}\n"
            "risk: high\n"
            "label_eligible: false\n"
            f"{VERDICT_END}\n"
        )
        assert parse_verdict_block(body) is None

    def test_rejects_mixed_delimiter_complete_blocks(self) -> None:
        body = (
            f"{VERDICT_START}\n"
            "risk: low\n"
            "label_eligible: true\n"
            f"{VERDICT_END}\n"
            "<!-- pr-risk-classifier:verdict -->\n"
            "risk: high\n"
            "label_eligible: false\n"
            "<!-- /pr-risk-classifier:verdict -->\n"
        )
        assert parse_verdict_block(body) is None

    def test_html_markers_stripped_outside_fence_fail_parse(self) -> None:
        published = simulate_add_comment_sanitizer(
            _verdict_body(html_markers=True)["body"]
        )
        assert "<!-- pr-risk-classifier:verdict -->" not in published
        assert parse_verdict_block(published) is None

    def test_stable_markers_survive_sanitizer_without_fence(self) -> None:
        published = simulate_add_comment_sanitizer(_verdict_body()["body"])
        parsed = parse_verdict_block(published)
        assert parsed is not None
        assert parsed.risk == "low"
        assert parsed.label_eligible is True

    def test_fenced_html_markers_survive_sanitizer(self) -> None:
        published = simulate_add_comment_sanitizer(
            _verdict_body(html_markers=True, fenced=True)["body"]
        )
        parsed = parse_verdict_block(published)
        assert parsed is not None
        assert parsed.label_eligible is True

    def test_publication_round_trip_applies_after_sanitize(self) -> None:
        published = simulate_add_comment_sanitizer(
            _verdict_body(risk="low", eligible="true", fenced=True)["body"]
        )
        d = decide_label_reconcile(
            allow=ALLOW,
            risk_defs_present=True,
            classification_labels="nightshift:risk-low",
            mode="apply-label",
            max_risk_for_label="low",
            agent_result="success",
            highest_result="skipped",
            draft=False,
            comments=[{"body": published, "user": {"login": VAULT}}],
        )
        assert d.action == "apply"
        assert d.target == "nightshift:risk-low"


class TestCommentBotLogin:
    def test_vault_when_token_present(self) -> None:
        assert comment_bot_login(vault_token_present=True) == DEFAULT_VAULT_BOT

    def test_actions_when_fallback(self) -> None:
        assert comment_bot_login(vault_token_present=False) == DEFAULT_ACTIONS_BOT


class TestSelectTrustedVerdict:
    def test_ignores_human_and_highest_default(self) -> None:
        comments = [
            _verdict_body(risk="low", eligible="true", author="attacker"),
            _verdict_body(risk="high", eligible="false", highest=True),
            _verdict_body(risk="medium", eligible="true", author=VAULT),
        ]
        parsed = select_trusted_agent_verdict(comments, trusted_actors={VAULT.lower()})
        assert parsed is not None
        assert parsed.risk == "medium"
        assert parsed.label_eligible is True

    def test_prefers_newest_trusted(self) -> None:
        comments = [
            _verdict_body(risk="low", eligible="true"),
            _verdict_body(risk="high", eligible="false"),
        ]
        parsed = select_trusted_agent_verdict(comments, trusted_actors={VAULT.lower()})
        assert parsed is not None
        assert parsed.risk == "high"
        assert parsed.label_eligible is False


def _decide(**overrides: object):
    base = {
        "allow": ALLOW,
        "risk_defs_present": True,
        "classification_labels": "nightshift:risk-low",
        "mode": "apply-label",
        "max_risk_for_label": "low",
        "agent_result": "success",
        "highest_result": "skipped",
        "draft": False,
        "comments": [_verdict_body(risk="low", eligible="true")],
    }
    base.update(overrides)
    return decide_label_reconcile(**base)  # type: ignore[arg-type]


class TestDecideLabelReconcile:
    def test_eligible_apply(self) -> None:
        d = _decide()
        assert d.action == "apply"
        assert d.target == "nightshift:risk-low"

    def test_comment_only_strips(self) -> None:
        d = _decide(mode="comment-only")
        assert d.action == "strip"

    def test_agent_failure_strips(self) -> None:
        d = _decide(agent_result="failure")
        assert d.action == "strip"

    def test_agent_cancelled_strips(self) -> None:
        d = _decide(agent_result="cancelled")
        assert d.action == "strip"

    def test_draft_strips(self) -> None:
        d = _decide(draft=True)
        assert d.action == "strip"

    def test_above_ceiling_strips(self) -> None:
        d = _decide(
            max_risk_for_label="low",
            comments=[_verdict_body(risk="high", eligible="true")],
        )
        assert d.action == "strip"
        assert "above ceiling" in d.reason

    def test_label_eligible_false_strips_even_within_ceiling(self) -> None:
        """Ceiling high + risk high + label_eligible false must not apply."""
        d = _decide(
            max_risk_for_label="high",
            comments=[_verdict_body(risk="high", eligible="false")],
        )
        assert d.action == "strip"
        assert "label_eligible is false" in d.reason

    def test_missing_label_eligible_strips(self) -> None:
        body = f"{VERDICT_START}\nrisk: low\n{VERDICT_END}\n"
        d = _decide(comments=[{"body": body, "user": {"login": VAULT}}])
        assert d.action == "strip"
        assert "no trusted complete" in d.reason

    def test_empty_allow_is_noop(self) -> None:
        d = _decide(allow=[])
        assert d.action == "noop"


def test_wrapper_avoids_gh_api_user_and_requires_label_eligible() -> None:
    """Drift guard: workflow stays aligned with the tested helpers."""
    text = (
        _root / ".github" / "workflows" / "obs-aw-pr-risk-classifier.yml"
    ).read_text(encoding="utf-8")
    assert "gh api user" not in text
    assert "COMMENT_BOT_LOGIN" in text
    assert "label_eligible" in text
    assert "elig_m" in text or "label_eligible:" in text
    assert "VERDICT_START" in text or "pr-risk-classifier:verdict" in text
