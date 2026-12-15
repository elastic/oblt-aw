"""
Unit tests for obs:pr-risk-classifier E2E harness and oracle.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "obs" / "e2e"))

import oracle_pr_risk_classifier_e2e as oracle
import pr_risk_classifier_e2e_harness as harness

TESTDATA_ROOT = ROOT / "testdata" / "agentic" / "pr-risk-classifier"
CONFIG_PATH = ROOT / "config" / "obs" / "e2e-pr-risk-classifier.json"
LIVE_CASE_ID = "empty-risk-defs-live"

HIGHEST_LEAF = "run-obs-aw-pull-request / pr-risk-classifier / highest-risk-comment"
RECONCILE_LEAF = "run-obs-aw-pull-request / pr-risk-classifier / reconcile-labels"
MODEL_CALL = "run-obs-aw-pull-request / pr-risk-classifier / pr-risk-classifier"
MODEL_LEAF = (
    "run-obs-aw-pull-request / pr-risk-classifier / pr-risk-classifier / conclusion"
)


def _live_case() -> dict:
    """Checked-in case.json — the production evidence source for the oracle."""
    return json.loads(
        (TESTDATA_ROOT / "cases" / LIVE_CASE_ID / "case.json").read_text(
            encoding="utf-8"
        )
    )


def _cfg() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _synthetic_live_outcome(**overrides: object) -> dict:
    branch = f"{harness.FIXTURE_BRANCH_PREFIX}run-1"
    base = {
        "workflow_id": "obs:pr-risk-classifier",
        "case_id": LIVE_CASE_ID,
        "layer": "e2e",
        "mode": "live",
        "agent_invoked": False,
        "pr_author": oracle.CANONICAL_ALLOWED_PR_AUTHOR,
        "pr_number": 42,
        "pr_head_branch": branch,
        "fixture": {
            "label": harness.FIXTURE_LABEL,
            "branch_prefix": harness.FIXTURE_BRANCH_PREFIX,
            "branch": branch,
            "pr_number": 42,
            "risk_defs_absent": True,
            "cleaned_up": True,
            "pr_closed": True,
            "branch_absent": True,
        },
        "path_gates": {"dashboard_enabled": True, "author_matches_allowed": True},
        "pr_risk_classifier": {
            "run_seen": True,
            "job_executed": True,
            "job_conclusion": "success",
            "matched_job_name": HIGHEST_LEAF,
            "reconcile_job_conclusion": "success",
            "reconcile_matched_job_name": RECONCILE_LEAF,
            "model_job_executed": False,
            "model_job_conclusion": "skipped",
            "model_matched_job_name": MODEL_CALL,
        },
        "pr_risk_classifier_comment": {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": False,
        },
        "labels": {"observed": [harness.FIXTURE_LABEL], "trigger_labels_applied": []},
    }
    base.update(overrides)
    return base


def _evaluate(
    outcome: dict,
    *,
    case_expectations: dict | None = None,
    case_trigger: dict | None = None,
) -> dict:
    case = _live_case()
    return oracle.evaluate_outcome(
        outcome,
        case_expectations=case["expectations"]
        if case_expectations is None
        else case_expectations,
        case_trigger=case["trigger"] if case_trigger is None else case_trigger,
    )


def _failed_ids(report: dict) -> set[str]:
    return {c["id"] for c in report["checks"] if not c["pass"]}


# --- harness: pre-mutation rejection -------------------------------------


@pytest.mark.parametrize("key", harness.REQUIRED_TRUE_TRIGGER_KEYS)
@pytest.mark.parametrize("bad", [False, "false", "true", None, 0, 1])
def test_run_live_case_rejects_every_required_true_flag_before_mutation(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    bad: object,
) -> None:
    """Each required-true flag, if false or mistyped, blocks before any remote call."""
    case = _live_case()
    case["trigger"] = dict(case["trigger"])
    case["trigger"][key] = bad
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(case), encoding="utf-8")

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise AssertionError(f"remote call must not run when {key}={bad!r}")

    monkeypatch.setattr(harness, "dashboard_enables_all", _boom)
    monkeypatch.setattr(harness, "list_pr_trigger_runs", _boom)
    monkeypatch.setattr(harness, "create_fixture_pr", _boom)

    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    reason = str(outcome["block_reason"])
    assert key in reason or "must be bool" in reason


def test_run_live_case_rejects_missing_required_flag_before_mutation(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in harness.REQUIRED_TRUE_TRIGGER_KEYS:
        case = _live_case()
        case["trigger"] = {k: v for k, v in case["trigger"].items() if k != key}
        case_dir = tmp_path / key
        case_dir.mkdir()
        (case_dir / "case.json").write_text(json.dumps(case), encoding="utf-8")

        def _boom(*_a: object, **_k: object) -> object:
            raise AssertionError("remote call must not run")

        monkeypatch.setattr(harness, "dashboard_enables_all", _boom)
        monkeypatch.setattr(harness, "create_fixture_pr", _boom)
        outcome = harness.run_live_case(case_dir, _cfg())
        assert outcome["blocked"] is True
        assert key in str(outcome["block_reason"])


@pytest.mark.parametrize(
    ("cfg_key", "value", "needle"),
    [
        ("poll_interval_seconds", 0, "poll_interval_seconds"),
        ("poll_timeout_seconds", 0, "poll_timeout_seconds"),
        ("poll_timeout_seconds", "abc", "poll_timeout_seconds"),
    ],
)
def test_run_live_case_rejects_bad_polling_before_mutation(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    cfg_key: str,
    value: object,
    needle: str,
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_live_case()), encoding="utf-8")

    def _boom(*_a: object, **_k: object) -> object:
        raise AssertionError("remote call must not run")

    monkeypatch.setattr(harness, "dashboard_enables_all", _boom)
    monkeypatch.setattr(harness, "create_fixture_pr", _boom)
    cfg = _cfg()
    cfg[cfg_key] = value
    outcome = harness.run_live_case(case_dir, cfg)
    assert outcome["blocked"] is True
    assert needle in str(outcome["block_reason"])


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c["e2e_pr"].update({"label": "e2e:other"}),
        lambda c: c["e2e_pr"].update({"branch_prefix": "e2e/pr-risk-classifier-evil/"}),
        lambda c: c["e2e_pr"].update({"branch_prefix": "e2e/pr-risk-classifier/x/"}),
        lambda c: c.update({"allowed_pr_author": "someone[bot]"}),
        lambda c: c.update({"required_dashboard_ids": ["obs:automerge"]}),
    ],
)
def test_run_live_case_rejects_bad_fixture_config_before_mutation(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, mutate: object
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_live_case()), encoding="utf-8")

    def _boom(*_a: object, **_k: object) -> object:
        raise AssertionError("remote call must not run")

    monkeypatch.setattr(harness, "dashboard_enables_all", _boom)
    monkeypatch.setattr(harness, "create_fixture_pr", _boom)
    cfg = copy.deepcopy(_cfg())
    mutate(cfg)  # type: ignore[operator]
    outcome = harness.run_live_case(case_dir, cfg)
    assert outcome["blocked"] is True


def test_trigger_bool_rejects_string_false() -> None:
    with pytest.raises(TypeError, match="must be bool|expected bool"):
        harness._trigger_bool(
            {"require_open_pr": "false"}, "require_open_pr", default=True
        )
    with pytest.raises(TypeError, match="must be bool|expected bool"):
        oracle._trigger_bool(
            {"force_empty_risk_defs": "false"},
            "force_empty_risk_defs",
            default=False,
        )


def test_normalize_fixture_branch_prefix() -> None:
    with pytest.raises(RuntimeError, match="exact event-guard prefix"):
        harness.normalize_fixture_branch_prefix("e2e/pr-risk-classifier-malicious/")
    with pytest.raises(RuntimeError, match="exact event-guard prefix"):
        harness.normalize_fixture_branch_prefix("e2e/pr-risk-classifier/nested/")
    assert (
        harness.normalize_fixture_branch_prefix("e2e/pr-risk-classifier")
        == harness.FIXTURE_BRANCH_PREFIX
    )


def test_run_live_case_reports_wrong_author_and_still_cleans_up(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_live_case()), encoding="utf-8")
    cleaned: list[int] = []
    monkeypatch.setattr(harness, "dashboard_enables_all", lambda _r, _i: (True, []))
    monkeypatch.setattr(harness, "list_pr_trigger_runs", lambda _r, _w: [])
    monkeypatch.setattr(
        harness,
        "create_fixture_pr",
        lambda _repo, _cfg, run_id, on_progress=None: {
            "number": 42,
            "url": "https://example.test/pr/42",
            "branch": f"{harness.FIXTURE_BRANCH_PREFIX}{run_id}",
            "headRefName": f"{harness.FIXTURE_BRANCH_PREFIX}{run_id}",
            "author_login": "unauthorized-bot[bot]",
            "commit_sha": "c" * 40,
            "risk_defs_absent": True,
        },
    )

    def fake_cleanup(_repo: str, number: int, _branch: str | None) -> dict:
        cleaned.append(number)
        return {"pr_closed": True, "branch_absent": True}

    monkeypatch.setattr(harness, "cleanup_fixture_pr", fake_cleanup)
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    assert "author" in str(outcome["block_reason"]).lower()
    assert cleaned == [42]


def test_run_live_case_cleanup_error_blocks_outcome(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cleanup failure must flip a would-be green outcome to blocked."""
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_live_case()), encoding="utf-8")
    branch = f"{harness.FIXTURE_BRANCH_PREFIX}run-1"
    monkeypatch.setenv("GITHUB_RUN_ID", "run-1")
    monkeypatch.setattr(harness, "dashboard_enables_all", lambda _r, _i: (True, []))
    monkeypatch.setattr(harness, "list_pr_trigger_runs", lambda _r, _w: [])
    monkeypatch.setattr(
        harness,
        "create_fixture_pr",
        lambda _repo, _cfg, run_id, on_progress=None: {
            "number": 42,
            "url": "https://example.test/pr/42",
            "branch": branch,
            "headRefName": branch,
            "author_login": harness.ALLOWED_AUTHOR,
            "commit_sha": "c" * 40,
            "risk_defs_absent": True,
        },
    )
    run_detail = {
        "databaseId": 7,
        "url": "https://example.test/run/7",
        "jobs": [
            {"name": HIGHEST_LEAF, "conclusion": "success"},
            {"name": RECONCILE_LEAF, "conclusion": "success"},
            {"name": MODEL_CALL, "conclusion": "skipped"},
        ],
    }
    monkeypatch.setattr(harness, "wait_for_route_run", lambda *_a, **_k: run_detail)
    monkeypatch.setattr(
        harness,
        "find_verdict_comment",
        lambda *_a, **_k: {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": False,
        },
    )
    monkeypatch.setattr(harness, "observed_labels", lambda *_a: [harness.FIXTURE_LABEL])

    def failing_cleanup(*_a: object, **_k: object) -> dict:
        raise RuntimeError("gh pr close failed")

    monkeypatch.setattr(harness, "cleanup_fixture_pr", failing_cleanup)
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    assert "cleanup" in str(outcome["block_reason"]).lower()
    assert outcome["fixture"]["cleaned_up"] is False
    assert _evaluate(outcome)["pass"] is False


def test_cleanup_fixture_pr_rejects_existing_branch_after_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(harness.subprocess, "run", lambda *_a, **_k: Proc())
    monkeypatch.setattr(harness.estc, "gh_json", lambda *_a, **_k: {"state": "CLOSED"})
    monkeypatch.setattr(harness, "fixture_branch_exists", lambda _r, _b: True)
    with pytest.raises(RuntimeError, match="still exists after closing PR"):
        harness.cleanup_fixture_pr(
            "elastic/oblt-aw", 42, f"{harness.FIXTURE_BRANCH_PREFIX}run-1"
        )


def test_cleanup_fixture_pr_rejects_pr_not_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(harness.subprocess, "run", lambda *_a, **_k: Proc())
    monkeypatch.setattr(harness.estc, "gh_json", lambda *_a, **_k: {"state": "OPEN"})
    with pytest.raises(RuntimeError, match="not CLOSED"):
        harness.cleanup_fixture_pr(
            "elastic/oblt-aw", 42, f"{harness.FIXTURE_BRANCH_PREFIX}run-1"
        )


def test_cleanup_fixture_pr_returns_absence_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(harness.subprocess, "run", lambda *_a, **_k: Proc())
    monkeypatch.setattr(harness.estc, "gh_json", lambda *_a, **_k: {"state": "CLOSED"})
    monkeypatch.setattr(harness, "fixture_branch_exists", lambda _r, _b: False)
    assert harness.cleanup_fixture_pr(
        "elastic/oblt-aw", 42, f"{harness.FIXTURE_BRANCH_PREFIX}run-1"
    ) == {"pr_closed": True, "branch_absent": True}


# --- harness: leaf job matcher -------------------------------------------


def test_leaf_matcher_requires_canonical_leaves() -> None:
    detail = {
        "jobs": [
            {
                "name": "run-obs-aw-pull-request / pr-risk-classifier",
                "conclusion": "success",
            },
            {"name": HIGHEST_LEAF, "conclusion": "success"},
            {"name": RECONCILE_LEAF, "conclusion": "success"},
            {"name": MODEL_CALL, "conclusion": "skipped"},
        ]
    }
    assert harness.highest_risk_job_executed(detail) is True
    assert harness.highest_risk_matched_job_name(detail) == HIGHEST_LEAF
    assert harness.reconcile_labels_matched_job_name(detail) == RECONCILE_LEAF
    assert harness.model_job_matched_name(detail) == MODEL_CALL
    assert harness.model_job_conclusion(detail) == "skipped"
    assert harness.model_job_executed(detail) is False
    assert harness.route_ready(detail) is True


def test_leaf_matcher_ignores_broad_wrapper_and_siblings() -> None:
    detail = {
        "jobs": [
            {
                "name": "run-obs-aw-pull-request / pr-risk-classifier",
                "conclusion": "success",
            },
            {
                "name": "run-obs-aw-pull-request / pr-risk-classifier / decide",
                "conclusion": "success",
            },
            {"name": RECONCILE_LEAF, "conclusion": "success"},
        ]
    }
    assert harness.highest_risk_job_executed(detail) is False
    assert harness.highest_risk_matched_job_name(detail) is None
    assert harness.route_ready(detail) is False


def test_leaf_matcher_skipped_highest_risk_is_not_executed() -> None:
    detail = {
        "jobs": [
            {"name": HIGHEST_LEAF, "conclusion": "skipped"},
            {"name": RECONCILE_LEAF, "conclusion": "success"},
        ]
    }
    assert harness.highest_risk_job_executed(detail) is False
    assert harness.route_ready(detail) is False


def test_route_ready_requires_reconcile_leaf() -> None:
    detail = {"jobs": [{"name": HIGHEST_LEAF, "conclusion": "success"}]}
    assert harness.highest_risk_job_executed(detail) is True
    assert harness.route_ready(detail) is False


def test_model_job_matched_when_lock_leaf_ran() -> None:
    detail = {"jobs": [{"name": MODEL_LEAF, "conclusion": "success"}]}
    assert harness.model_job_matched_name(detail) == MODEL_LEAF
    assert harness.model_job_conclusion(detail) == "success"
    assert harness.model_job_executed(detail) is True


def test_model_job_prefers_executed_leaf_over_skipped_call() -> None:
    detail = {
        "jobs": [
            {"name": MODEL_CALL, "conclusion": "skipped"},
            {"name": MODEL_LEAF, "conclusion": "success"},
        ]
    }
    assert harness.model_job_matched_name(detail) == MODEL_LEAF
    assert harness.model_job_executed(detail) is True


def test_model_job_absent_is_not_skipped() -> None:
    detail = {"jobs": [{"name": HIGHEST_LEAF, "conclusion": "success"}]}
    assert harness.model_job_match(detail) is None
    assert harness.model_job_conclusion(detail) is None
    assert harness.model_job_executed(detail) is False


def test_parse_verdict_comment() -> None:
    body = (
        f"{harness.HIGHEST_DEFAULT_MARKER}\n\n{harness.VERDICT_MARKER}\n"
        "risk: high\nlabel_eligible: false\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    parsed = harness.parse_verdict_comment(body)
    assert parsed is not None
    assert parsed["verdict_risk"] == "high"
    assert parsed["label_eligible"] is False
    assert harness.parse_verdict_comment(harness.HIGHEST_DEFAULT_MARKER) is None
    assert harness.parse_verdict_comment(harness.VERDICT_MARKER) is None


def test_parse_verdict_comment_rejects_outside_block_fields() -> None:
    body = (
        f"{harness.HIGHEST_DEFAULT_MARKER}\n"
        "risk: high\nlabel_eligible: false\n"
        f"{harness.VERDICT_MARKER}\n"
        "risk: low\nlabel_eligible: true\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    parsed = harness.parse_verdict_comment(body)
    assert parsed is not None
    assert parsed["verdict_risk"] == "low"
    assert parsed["label_eligible"] is True


def test_parse_verdict_comment_rejects_conflicting_blocks() -> None:
    body = (
        f"{harness.VERDICT_MARKER}\n"
        "risk: low\nlabel_eligible: true\n"
        f"{harness.VERDICT_END_MARKER}\n"
        f"{harness.VERDICT_MARKER}\n"
        "risk: high\nlabel_eligible: false\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    assert harness.parse_verdict_comment(body) is None


def test_parse_verdict_comment_rejects_annotated_duplicates() -> None:
    body = (
        f"{harness.HIGHEST_DEFAULT_MARKER}\n\n{harness.VERDICT_MARKER}\n"
        "risk: low\n"
        "risk: high # auth change\n"
        "label_eligible: true\n"
        "label_eligible: false # unavailable diff\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    assert harness.parse_verdict_comment(body) is None


# --- oracle ---------------------------------------------------------------


def test_oracle_happy_path_passes() -> None:
    report = _evaluate(_synthetic_live_outcome())
    assert report["pass"] is True, _failed_ids(report)


def test_case_json_schema_matches_oracle_required_keys() -> None:
    case = _live_case()
    assert oracle.case_expectations_schema_error("live", case["expectations"]) is None
    assert oracle.case_trigger_schema_error(case["trigger"]) is None
    assert tuple(case["trigger"]) == harness.REQUIRED_TRUE_TRIGGER_KEYS


def test_canonical_constants_lockstep() -> None:
    assert oracle.CANONICAL_ALLOWED_PR_AUTHOR == harness.ALLOWED_AUTHOR
    assert oracle.CANONICAL_FIXTURE_LABEL == harness.FIXTURE_LABEL
    assert oracle.CANONICAL_FIXTURE_BRANCH_PREFIX == harness.FIXTURE_BRANCH_PREFIX
    assert oracle.CANONICAL_HIGHEST_RISK_JOB_SUFFIX == harness.HIGHEST_RISK_LEAF_SUFFIX
    assert oracle.CANONICAL_RECONCILE_JOB_SUFFIX == harness.RECONCILE_LABELS_LEAF_SUFFIX
    assert oracle.CANONICAL_HIGHEST_DEFAULT_MARKER == harness.HIGHEST_DEFAULT_MARKER
    assert oracle.CANONICAL_VERDICT_MARKER == harness.VERDICT_MARKER
    assert oracle.CANONICAL_VERDICT_END_MARKER == harness.VERDICT_END_MARKER
    assert oracle.CANONICAL_MODEL_CALL_SUFFIX == harness.MODEL_CALL_SUFFIX
    assert oracle.CANONICAL_MODEL_JOB_SUFFIX == harness.MODEL_LEAF_SUFFIX
    assert oracle.CANONICAL_FORBIDDEN_TRIGGER_LABELS == harness.FORBIDDEN_TRIGGER_LABELS
    assert (
        oracle.CANONICAL_VERDICT_COMMENT_ACTORS
        == harness.TRUSTED_VERDICT_COMMENT_ACTORS
    )
    assert tuple(harness.COMMENT_MARKERS) == tuple(
        _cfg()["pr_risk_classifier_comment_markers"]
    )
    assert _cfg()["allowed_pr_author"] == harness.ALLOWED_AUTHOR


@pytest.mark.parametrize(
    "expectations", [{}, {"typo": True}, {"dashboard_enabled": True}]
)
def test_oracle_rejects_empty_typo_or_partial_expectations(
    expectations: dict,
) -> None:
    """Empty mapping would be falsy; use a non-None sentinel path for each."""
    report = oracle.evaluate_outcome(
        _synthetic_live_outcome(),
        case_expectations=expectations,
        case_trigger=_live_case()["trigger"],
    )
    assert report["pass"] is False
    assert "case_expectations" in _failed_ids(report)


def test_oracle_rejects_empty_trigger() -> None:
    report = oracle.evaluate_outcome(
        _synthetic_live_outcome(),
        case_expectations=_live_case()["expectations"],
        case_trigger={},
    )
    assert report["pass"] is False
    assert "case_trigger" in _failed_ids(report)


@pytest.mark.parametrize("key", harness.REQUIRED_TRUE_TRIGGER_KEYS)
def test_oracle_rejects_each_required_trigger_false(key: str) -> None:
    trigger = dict(_live_case()["trigger"])
    trigger[key] = False
    report = _evaluate(_synthetic_live_outcome(), case_trigger=trigger)
    assert report["pass"] is False
    failed = _failed_ids(report)
    assert failed & {"case_trigger", "case_trigger_enforced"}


def test_oracle_ignores_outcome_embedded_expectations() -> None:
    outcome = _synthetic_live_outcome(expectations={"typo": True}, trigger={})
    assert _evaluate(outcome)["pass"] is True


def test_oracle_blocked_outcome_fails() -> None:
    report = _evaluate(
        {
            "workflow_id": "obs:pr-risk-classifier",
            "case_id": LIVE_CASE_ID,
            "layer": "e2e",
            "mode": "live",
            "blocked": True,
            "block_reason": "Dashboard missing required ids",
        }
    )
    assert report["pass"] is False
    assert report["block_reason"]


def test_oracle_rejects_missing_fixture_identity() -> None:
    report = _evaluate(_synthetic_live_outcome(pr_number=None, fixture={}))
    assert "fixture_identity" in _failed_ids(report)


@pytest.mark.parametrize(
    "pr_head",
    ["", "e2e/pr-risk-classifier-malicious/run-1", "e2e/pr-risk-classifier/other"],
)
def test_oracle_rejects_bad_pr_head_branch(pr_head: str) -> None:
    report = _evaluate(_synthetic_live_outcome(pr_head_branch=pr_head))
    assert "fixture_identity" in _failed_ids(report)


def test_oracle_rejects_wrong_fixture_branch_prefix() -> None:
    branch = "e2e/pr-risk-classifier-malicious/run-1"
    outcome = _synthetic_live_outcome(pr_head_branch=branch)
    outcome["fixture"]["branch"] = branch
    assert "fixture_identity" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_risk_defs_not_proven_absent() -> None:
    outcome = _synthetic_live_outcome()
    outcome["fixture"]["risk_defs_absent"] = "true"
    assert "fixture_identity" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_wrong_or_missing_author() -> None:
    for author in ("unauthorized-bot[bot]", ""):
        report = _evaluate(
            _synthetic_live_outcome(
                pr_author=author,
                path_gates={"dashboard_enabled": True, "author_matches_allowed": True},
            )
        )
        assert "author_allowed" in _failed_ids(report)


def test_oracle_rejects_dashboard_not_enabled() -> None:
    report = _evaluate(_synthetic_live_outcome(path_gates={"dashboard_enabled": False}))
    assert "dashboard_enabled" in _failed_ids(report)


@pytest.mark.parametrize(
    "prc",
    [
        # overall run conclusion must not substitute the named job
        {
            "run_seen": True,
            "job_executed": False,
            "job_conclusion": None,
            "conclusion": "success",
        },
        # missing leaf identity
        {
            "job_executed": True,
            "job_conclusion": "success",
            "matched_job_name": "",
            "reconcile_job_conclusion": "success",
            "reconcile_matched_job_name": RECONCILE_LEAF,
            "model_job_executed": False,
        },
        # wrong leaf (sibling)
        {
            "job_executed": True,
            "job_conclusion": "success",
            "matched_job_name": "run-obs-aw-pull-request / pr-risk-classifier / decide",
            "reconcile_job_conclusion": "success",
            "reconcile_matched_job_name": RECONCILE_LEAF,
            "model_job_executed": False,
        },
        # reconcile not successful
        {
            "job_executed": True,
            "job_conclusion": "success",
            "matched_job_name": HIGHEST_LEAF,
            "reconcile_job_conclusion": "failure",
            "reconcile_matched_job_name": RECONCILE_LEAF,
            "model_job_executed": False,
        },
    ],
)
def test_oracle_rejects_bad_leaf_evidence(prc: dict) -> None:
    report = _evaluate(_synthetic_live_outcome(pr_risk_classifier=prc))
    assert "highest_risk_job_executed" in _failed_ids(report)


def test_oracle_rejects_model_job_executed() -> None:
    outcome = _synthetic_live_outcome()
    outcome["pr_risk_classifier"]["model_job_executed"] = True
    outcome["pr_risk_classifier"]["model_job_conclusion"] = "success"
    outcome["pr_risk_classifier"]["model_matched_job_name"] = MODEL_LEAF
    assert "model_job_skipped" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_missing_model_skip_evidence() -> None:
    """Absence of the model leaf is not proof it was skipped."""
    outcome = _synthetic_live_outcome()
    outcome["pr_risk_classifier"]["model_job_executed"] = False
    outcome["pr_risk_classifier"]["model_job_conclusion"] = None
    outcome["pr_risk_classifier"]["model_matched_job_name"] = None
    assert "model_job_skipped" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_executed_model_without_conclusion_field() -> None:
    outcome = _synthetic_live_outcome()
    outcome["pr_risk_classifier"]["model_job_executed"] = False
    outcome["pr_risk_classifier"]["model_job_conclusion"] = "success"
    outcome["pr_risk_classifier"]["model_matched_job_name"] = MODEL_LEAF
    assert "model_job_skipped" in _failed_ids(_evaluate(outcome))


@pytest.mark.parametrize(
    "comment",
    [
        None,
        {},
        {
            "id": 1,
            "markers_present": {},
            "verdict_risk": "high",
            "label_eligible": False,
        },
        {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {
                harness.HIGHEST_DEFAULT_MARKER: True,
                harness.VERDICT_MARKER: False,
                harness.VERDICT_END_MARKER: True,
            },
            "verdict_risk": "high",
            "label_eligible": False,
        },
        {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "low",
            "label_eligible": False,
        },
        {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": True,
        },
        {
            "id": 1,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": None,
        },
        {
            "id": 1,
            "user": "other-app[bot]",
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": False,
        },
        {
            "id": 1,
            "markers_present": {m: True for m in harness.COMMENT_MARKERS},
            "verdict_risk": "high",
            "label_eligible": False,
        },
    ],
)
def test_oracle_rejects_bad_comment_evidence(comment: object) -> None:
    report = _evaluate(_synthetic_live_outcome(pr_risk_classifier_comment=comment))
    assert "highest_risk_comment" in _failed_ids(report)


@pytest.mark.parametrize(
    "labels",
    [
        {"observed": [harness.FIXTURE_LABEL, "oblt-aw/ai/merge-ready"]},
        # producer-derived empty list must not override observed labels
        {
            "observed": [harness.FIXTURE_LABEL, "oblt-aw/ai/merge-ready"],
            "trigger_labels_applied": [],
        },
        {"observed": "oblt-aw/ai/merge-ready"},
        {},
        {"observed": []},
    ],
)
def test_oracle_rejects_trigger_label_or_bad_label_evidence(labels: dict) -> None:
    report = _evaluate(_synthetic_live_outcome(labels=labels))
    assert "no_trigger_label_applied" in _failed_ids(report)


@pytest.mark.parametrize(
    "fixture_patch",
    [
        {"cleaned_up": False, "cleanup_error": "gh pr close failed"},
        {"cleaned_up": True, "cleanup_error": "late error"},
        {"cleaned_up": True, "pr_closed": False},
        {"cleaned_up": True, "branch_absent": False},
        {"cleaned_up": True, "branch_absent": None},
    ],
)
def test_oracle_rejects_cleanup_without_side_effect_evidence(
    fixture_patch: dict,
) -> None:
    outcome = _synthetic_live_outcome()
    outcome["fixture"].update(fixture_patch)
    assert "fixture_cleaned_up" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_missing_cleanup_flags_entirely() -> None:
    outcome = _synthetic_live_outcome()
    for key in ("cleaned_up", "pr_closed", "branch_absent"):
        outcome["fixture"].pop(key)
    assert "fixture_cleaned_up" in _failed_ids(_evaluate(outcome))


def test_oracle_rejects_wrong_workflow_id() -> None:
    report = _evaluate(_synthetic_live_outcome(workflow_id="obs:automerge"))
    assert "workflow_id" in _failed_ids(report)


def test_oracle_main_rejects_case_id_mismatch(tmp_path: pathlib.Path) -> None:
    outcome_path = tmp_path / "outcome.json"
    report_path = tmp_path / "report.json"
    outcome_path.write_text(
        json.dumps({"workflow_id": WORKFLOW_ID, "case_id": "other", "mode": "live"}),
        encoding="utf-8",
    )
    argv = [
        "--outcome-path",
        str(outcome_path),
        "--report-path",
        str(report_path),
        "--summary-path",
        str(tmp_path / "summary.json"),
        "--testdata-root",
        str(TESTDATA_ROOT),
        "--expected-case-id",
        LIVE_CASE_ID,
    ]
    assert oracle.main(argv) == 2
    assert not report_path.exists()


WORKFLOW_ID = "obs:pr-risk-classifier"


def test_oracle_main_passes_checked_in_case(tmp_path: pathlib.Path) -> None:
    outcome_path = tmp_path / "outcome.json"
    outcome_path.write_text(json.dumps(_synthetic_live_outcome()), encoding="utf-8")
    argv = [
        "--outcome-path",
        str(outcome_path),
        "--report-path",
        str(tmp_path / "report.json"),
        "--summary-path",
        str(tmp_path / "summary.json"),
        "--testdata-root",
        str(TESTDATA_ROOT),
        "--expected-case-id",
        LIVE_CASE_ID,
    ]
    assert oracle.main(argv) == 0


# --- low-risk Automerge case ---------------------------------------------

LOW_CASE_ID = "low-risk-automerge-live"
AUTOMERGE_MERGE_LEAF = "run-obs-aw-pull-request / automerge / automerge"


def _low_case() -> dict:
    return json.loads(
        (TESTDATA_ROOT / "cases" / LOW_CASE_ID / "case.json").read_text(
            encoding="utf-8"
        )
    )


def _synthetic_low_outcome(**overrides: object) -> dict:
    branch = f"{harness.LOW_FIXTURE_BRANCH_PREFIX}run-1"
    base_branch = f"{harness.LOW_BASE_BRANCH_PREFIX}run-1"
    base = {
        "workflow_id": "obs:pr-risk-classifier",
        "case_id": LOW_CASE_ID,
        "layer": "e2e",
        "mode": "live",
        "agent_invoked": True,
        "pr_author": oracle.CANONICAL_ALLOWED_PR_AUTHOR,
        "pr_number": 99,
        "pr_head_branch": branch,
        "pr_base_branch": base_branch,
        "fixture": {
            "label": harness.LOW_FIXTURE_LABEL,
            "branch_prefix": harness.LOW_FIXTURE_BRANCH_PREFIX,
            "base_branch_prefix": harness.LOW_BASE_BRANCH_PREFIX,
            "branch": branch,
            "base_branch": base_branch,
            "pr_number": 99,
            "risk_defs_absent": False,
            "risk_defs_seeded": True,
            "cleaned_up": True,
            "head_absent": True,
            "base_absent": True,
        },
        "path_gates": {"dashboard_enabled": True, "author_matches_allowed": True},
        "pr_risk_classifier": {
            "run_seen": True,
            "job_executed": False,
            "job_conclusion": "skipped",
            "matched_job_name": HIGHEST_LEAF,
            "reconcile_job_conclusion": "success",
            "reconcile_matched_job_name": RECONCILE_LEAF,
            "model_job_executed": True,
            "model_job_conclusion": "success",
            "model_matched_job_name": MODEL_LEAF,
        },
        "pr_risk_classifier_comment": {
            "id": 2,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {
                harness.VERDICT_MARKER: True,
                harness.VERDICT_END_MARKER: True,
                harness.HIGHEST_DEFAULT_MARKER: False,
            },
            "verdict_risk": "low",
            "label_eligible": True,
        },
        "labels": {
            "observed": [harness.LOW_FIXTURE_LABEL, harness.MERGE_READY_LABEL],
            "trigger_label": harness.MERGE_READY_LABEL,
            "trigger_label_present": True,
        },
        "automerge": {
            "run_seen": True,
            "job_executed": True,
            "job_conclusion": "success",
            "matched_job_name": AUTOMERGE_MERGE_LEAF,
            "merged": True,
            "merged_at": "2026-01-01T00:00:00Z",
        },
    }
    base.update(overrides)
    return base


def _evaluate_low(
    outcome: dict,
    *,
    case_expectations: dict | None = None,
    case_trigger: dict | None = None,
) -> dict:
    case = _low_case()
    return oracle.evaluate_outcome(
        outcome,
        case_expectations=case["expectations"]
        if case_expectations is None
        else case_expectations,
        case_trigger=case["trigger"] if case_trigger is None else case_trigger,
    )


def test_low_risk_case_json_schema_matches_oracle() -> None:
    case = _low_case()
    assert oracle.case_expectations_schema_error("live", case["expectations"]) is None
    assert oracle.case_trigger_schema_error(case["trigger"], low_risk=True) is None
    assert set(case["trigger"]) == set(harness.REQUIRED_TRUE_TRIGGER_KEYS_LOW_RISK)
    assert set(case["expectations"]) == set(oracle._LIVE_LOW_RISK_EXPECTATION_KEYS)


def test_low_risk_canonical_constants_lockstep() -> None:
    assert oracle.CANONICAL_LOW_FIXTURE_LABEL == harness.LOW_FIXTURE_LABEL
    assert (
        oracle.CANONICAL_LOW_FIXTURE_BRANCH_PREFIX == harness.LOW_FIXTURE_BRANCH_PREFIX
    )
    assert oracle.CANONICAL_LOW_BASE_BRANCH_PREFIX == harness.LOW_BASE_BRANCH_PREFIX
    assert oracle.CANONICAL_MERGE_READY_LABEL == harness.MERGE_READY_LABEL
    assert (
        oracle.CANONICAL_AUTOMERGE_MERGE_LEAF_SUFFIX
        == harness.AUTOMERGE_MERGE_LEAF_SUFFIX
    )
    low_cfg = _cfg()["low_risk_automerge"]
    assert low_cfg["e2e_pr"]["label"] == harness.LOW_FIXTURE_LABEL
    assert low_cfg["e2e_pr"]["branch_prefix"] == harness.LOW_FIXTURE_BRANCH_PREFIX
    assert low_cfg["policy_apm_path"]
    assert (ROOT / low_cfg["policy_apm_path"]).is_file()
    assert (ROOT / low_cfg["risk_fragment_source_path"]).is_file()


def test_oracle_low_risk_happy_path_passes() -> None:
    report = _evaluate_low(_synthetic_low_outcome())
    assert report["pass"] is True, _failed_ids(report)


@pytest.mark.parametrize("key", harness.REQUIRED_TRUE_TRIGGER_KEYS_LOW_RISK)
def test_run_low_risk_rejects_required_true_flag_before_mutation(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
) -> None:
    case = _low_case()
    case["trigger"] = dict(case["trigger"])
    case["trigger"][key] = False
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(case), encoding="utf-8")

    def _boom(*_a: object, **_k: object) -> object:
        raise AssertionError(f"remote call must not run when {key}=false")

    monkeypatch.setattr(harness, "dashboard_enables_all", _boom)
    monkeypatch.setattr(harness, "create_stacked_low_risk_fixture", _boom)
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    assert key in str(outcome["block_reason"])


def test_oracle_low_risk_rejects_missing_merge() -> None:
    outcome = _synthetic_low_outcome()
    outcome["automerge"] = {
        "run_seen": True,
        "job_executed": False,
        "job_conclusion": None,
        "matched_job_name": None,
        "merged": False,
    }
    report = _evaluate_low(outcome)
    assert "automerge_merged" in _failed_ids(report)


def test_oracle_low_risk_rejects_high_verdict() -> None:
    outcome = _synthetic_low_outcome()
    outcome["pr_risk_classifier_comment"]["verdict_risk"] = "high"
    outcome["pr_risk_classifier_comment"]["label_eligible"] = False
    report = _evaluate_low(outcome)
    assert "low_risk_comment" in _failed_ids(report)


def test_oracle_low_risk_rejects_missing_highest_default_marker_evidence() -> None:
    """Absence of the highest-default key must not satisfy low_risk_comment."""
    outcome = _synthetic_low_outcome()
    markers = dict(outcome["pr_risk_classifier_comment"]["markers_present"])
    markers.pop(harness.HIGHEST_DEFAULT_MARKER, None)
    outcome["pr_risk_classifier_comment"]["markers_present"] = markers
    report = _evaluate_low(outcome)
    assert "low_risk_comment" in _failed_ids(report)


def test_oracle_low_risk_rejects_mistyped_highest_default_marker() -> None:
    outcome = _synthetic_low_outcome()
    outcome["pr_risk_classifier_comment"]["markers_present"][
        harness.HIGHEST_DEFAULT_MARKER
    ] = "false"
    report = _evaluate_low(outcome)
    assert "low_risk_comment" in _failed_ids(report)


def _patch_low_risk_happy_path(
    monkeypatch: pytest.MonkeyPatch,
    *,
    merge_state: dict | None = None,
    cleanup: dict | object | None = None,
) -> list[tuple[str | None, str | None]]:
    """Shared mocks for low-risk live orchestration; returns cleanup call log."""
    head = f"{harness.LOW_FIXTURE_BRANCH_PREFIX}run-1"
    base = f"{harness.LOW_BASE_BRANCH_PREFIX}run-1"
    monkeypatch.setenv("GITHUB_RUN_ID", "run-1")
    monkeypatch.setattr(harness, "dashboard_enables_all", lambda _r, _i: (True, []))
    monkeypatch.setattr(harness, "list_pr_trigger_runs", lambda _r, _w: [])
    monkeypatch.setattr(
        harness,
        "create_stacked_low_risk_fixture",
        lambda _repo, _cfg, run_id: {
            "number": 99,
            "url": "https://example.test/pr/99",
            "branch": head,
            "base_branch": base,
            "headRefName": head,
            "baseRefName": base,
            "author_login": harness.ALLOWED_AUTHOR,
            "commit_sha": "d" * 40,
            "marker_path": harness.LOW_MARKER_PATH,
            "policy_commit_sha": "e" * 40,
            "risk_defs_absent": False,
            "risk_defs_seeded": True,
        },
    )
    model_run = {
        "databaseId": 11,
        "url": "https://example.test/run/11",
        "jobs": [
            {"name": MODEL_LEAF, "conclusion": "success"},
            {"name": RECONCILE_LEAF, "conclusion": "success"},
            {"name": HIGHEST_LEAF, "conclusion": "skipped"},
        ],
    }
    monkeypatch.setattr(
        harness, "wait_for_model_route_run", lambda *_a, **_k: model_run
    )
    monkeypatch.setattr(
        harness,
        "find_model_verdict_comment",
        lambda *_a, **_k: {
            "id": 2,
            "user": harness.ALLOWED_AUTHOR,
            "markers_present": {
                harness.VERDICT_MARKER: True,
                harness.VERDICT_END_MARKER: True,
                harness.HIGHEST_DEFAULT_MARKER: False,
            },
            "verdict_risk": "low",
            "label_eligible": True,
        },
    )
    monkeypatch.setattr(harness.automerge, "wait_for_label", lambda *_a, **_k: True)
    am_run = {
        "databaseId": 12,
        "url": "https://example.test/run/12",
        "jobs": [{"name": AUTOMERGE_MERGE_LEAF, "conclusion": "success"}],
    }
    monkeypatch.setattr(
        harness.automerge, "wait_for_pr_route_run", lambda *_a, **_k: am_run
    )
    monkeypatch.setattr(
        harness.automerge,
        "wait_for_approving_review",
        lambda *_a, **_k: {"id": 1, "state": "APPROVED"},
    )
    monkeypatch.setattr(
        harness.automerge,
        "wait_for_merged",
        lambda *_a, **_k: (
            merge_state
            if merge_state is not None
            else {"merged": True, "merged_at": "2026-01-01T00:00:00Z"}
        ),
    )
    monkeypatch.setattr(
        harness,
        "observed_labels",
        lambda *_a: [harness.LOW_FIXTURE_LABEL, harness.MERGE_READY_LABEL],
    )
    cleaned: list[tuple[str | None, str | None]] = []

    def fake_cleanup(
        _repo: str,
        *,
        pr_number: int | None = None,
        head_branch: str | None = None,
        base_branch: str | None = None,
        merged: bool = False,
    ) -> dict:
        cleaned.append((head_branch, base_branch))
        if isinstance(cleanup, Exception):
            raise cleanup
        if isinstance(cleanup, dict):
            return cleanup
        return {
            "completed": True,
            "head_absent": True,
            "base_absent": True,
            "error": None,
        }

    monkeypatch.setattr(harness.am_all, "cleanup_stacked_fixture", fake_cleanup)
    return cleaned


def test_run_low_risk_merge_false_blocks_and_cleans_both_branches(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_low_case()), encoding="utf-8")
    cleaned = _patch_low_risk_happy_path(
        monkeypatch, merge_state={"merged": False, "merged_at": None}
    )
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    assert "merge" in str(outcome["block_reason"]).lower()
    assert cleaned == [
        (
            f"{harness.LOW_FIXTURE_BRANCH_PREFIX}run-1",
            f"{harness.LOW_BASE_BRANCH_PREFIX}run-1",
        )
    ]
    assert _evaluate_low(outcome)["pass"] is False


def test_run_low_risk_cleanup_error_blocks_outcome(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_low_case()), encoding="utf-8")
    cleaned = _patch_low_risk_happy_path(
        monkeypatch, cleanup=RuntimeError("stacked cleanup failed")
    )
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome["blocked"] is True
    assert "cleanup" in str(outcome["block_reason"]).lower()
    assert outcome["fixture"]["cleaned_up"] is False
    assert cleaned == [
        (
            f"{harness.LOW_FIXTURE_BRANCH_PREFIX}run-1",
            f"{harness.LOW_BASE_BRANCH_PREFIX}run-1",
        )
    ]
    assert _evaluate_low(outcome)["pass"] is False


def test_run_low_risk_happy_path_outcome_passes_oracle(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_low_case()), encoding="utf-8")
    _patch_low_risk_happy_path(monkeypatch)
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome.get("blocked") is not True
    assert outcome["automerge"]["merged"] is True
    assert outcome["fixture"]["cleaned_up"] is True
    assert outcome["fixture"]["head_absent"] is True
    assert outcome["fixture"]["base_absent"] is True
    assert _evaluate_low(outcome)["pass"] is True, _failed_ids(_evaluate_low(outcome))


def test_run_low_risk_keeps_classifier_caller_run_eligible_for_automerge(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Automerge may succeed on the same caller run as the model route."""
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps(_low_case()), encoding="utf-8")
    _patch_low_risk_happy_path(monkeypatch)
    model_run_id = 11
    seen_excludes: list[set[int]] = []

    def capture_am_wait(*_a: object, **kwargs: object) -> dict:
        excluded = kwargs.get("exclude_run_ids") or set()
        seen_excludes.append(set(excluded))  # type: ignore[arg-type]
        assert model_run_id not in excluded
        return {
            "databaseId": model_run_id,
            "url": "https://example.test/run/11",
            "jobs": [{"name": AUTOMERGE_MERGE_LEAF, "conclusion": "success"}],
        }

    monkeypatch.setattr(harness.automerge, "wait_for_pr_route_run", capture_am_wait)
    outcome = harness.run_live_case(case_dir, _cfg())
    assert outcome.get("blocked") is not True
    assert seen_excludes and model_run_id not in seen_excludes[0]
    assert outcome["automerge"]["run_id"] == model_run_id
    assert _evaluate_low(outcome)["pass"] is True, _failed_ids(_evaluate_low(outcome))


def test_parse_model_verdict_rejects_highest_default_marker() -> None:
    body = (
        f"{harness.HIGHEST_DEFAULT_MARKER}\n"
        f"{harness.VERDICT_MARKER}\n"
        "risk: low\n"
        "label_eligible: true\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    assert harness.parse_model_verdict_comment(body) is None


def test_parse_model_verdict_accepts_low() -> None:
    body = (
        f"{harness.VERDICT_MARKER}\n"
        "risk: low\n"
        "label_eligible: true\n"
        f"{harness.VERDICT_END_MARKER}\n"
    )
    parsed = harness.parse_model_verdict_comment(body)
    assert parsed is not None
    assert parsed["verdict_risk"] == "low"
    assert parsed["label_eligible"] is True
