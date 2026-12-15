#!/usr/bin/env python3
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

"""Structured oracle for obs:pr-risk-classifier live E2E outcomes.

Supports two live cases:

* empty-risk-defs-live — highest-risk-comment, high verdict, model skipped,
  no Automerge trigger label, fixture cleanup.
* low-risk-automerge-live — model leaf, low verdict, merge-ready applied,
  Automerge merge into stacked base, stacked cleanup.

Never compares free-text prose.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

WORKFLOW_ID = "obs:pr-risk-classifier"
CANONICAL_ALLOWED_PR_AUTHOR = "elastic-vault-github-plugin-prod[bot]"
CANONICAL_FIXTURE_BRANCH_PREFIX = "e2e/pr-risk-classifier/"
CANONICAL_FIXTURE_LABEL = "e2e:pr-risk-classifier"
CANONICAL_LOW_FIXTURE_BRANCH_PREFIX = "e2e/pr-risk-classifier-low/"
CANONICAL_LOW_BASE_BRANCH_PREFIX = "e2e/pr-risk-classifier-low/base/"
CANONICAL_LOW_FIXTURE_LABEL = "e2e:pr-risk-classifier-low"
CANONICAL_HIGHEST_RISK_JOB_SUFFIX = " / pr-risk-classifier / highest-risk-comment"
CANONICAL_RECONCILE_JOB_SUFFIX = " / pr-risk-classifier / reconcile-labels"
CANONICAL_MODEL_CALL_SUFFIX = " / pr-risk-classifier / pr-risk-classifier"
CANONICAL_MODEL_JOB_SUFFIX = " / pr-risk-classifier / pr-risk-classifier / conclusion"
CANONICAL_AUTOMERGE_MERGE_LEAF_SUFFIX = " / automerge / automerge"
CANONICAL_HIGHEST_DEFAULT_MARKER = "<!-- obs-aw-pr-risk-classifier:highest-default -->"
CANONICAL_VERDICT_MARKER = "---pr-risk-classifier:verdict---"
CANONICAL_VERDICT_END_MARKER = "---/pr-risk-classifier:verdict---"
CANONICAL_VERDICT_RISK = "high"
CANONICAL_LOW_VERDICT_RISK = "low"
CANONICAL_MERGE_READY_LABEL = "oblt-aw/ai/merge-ready"
CANONICAL_FORBIDDEN_TRIGGER_LABELS = (CANONICAL_MERGE_READY_LABEL,)
CANONICAL_VERDICT_COMMENT_ACTORS = frozenset(
    {
        "elastic-vault-github-plugin-prod[bot]",
        "github-actions[bot]",
    }
)

_LIVE_REQUIRED_EXPECTATION_KEYS = (
    "dashboard_enabled",
    "highest_risk_job_executed",
    "highest_risk_comment",
    "model_job_skipped",
    "no_trigger_label_applied",
)

_LIVE_LOW_RISK_EXPECTATION_KEYS = (
    "dashboard_enabled",
    "model_job_executed",
    "low_risk_comment",
    "trigger_label_applied",
    "automerge_merged",
)

_LIVE_REQUIRED_TRIGGER_BOOL_KEYS = (
    "require_open_pr",
    "force_empty_risk_defs",
    "require_allowed_pr_author",
    "wait_pr_risk_classifier",
)

_LIVE_LOW_RISK_TRIGGER_BOOL_KEYS = (
    "require_open_pr",
    "force_stacked_policy_base",
    "require_allowed_pr_author",
    "wait_pr_risk_classifier",
    "wait_automerge",
    "expect_merge",
)


def _is_low_risk_automerge_case(expectations: dict[str, Any]) -> bool:
    return "automerge_merged" in expectations


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _check(
    checks: list[dict[str, Any]], check_id: str, passed: bool, detail: str
) -> None:
    checks.append({"id": check_id, "pass": passed, "detail": detail})


def _failed_checks(report: dict[str, Any]) -> list[dict[str, Any]]:
    checks = report.get("checks") or []
    if not isinstance(checks, list):
        return []
    return [item for item in checks if isinstance(item, dict) and not item.get("pass")]


def _primary_failure_detail(report: dict[str, Any]) -> str | None:
    if report.get("block_reason"):
        return str(report["block_reason"])
    failed = _failed_checks(report)
    if not failed:
        return None
    first = failed[0]
    return f"{first.get('id')}: {first.get('detail')}"


def _emit_oracle_failure_logs(report: dict[str, Any]) -> None:
    detail = _primary_failure_detail(report)
    if detail and os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
        print(f"::error::E2E oracle failed: {detail.splitlines()[0]}", flush=True)
    print("Oracle failed checks:", flush=True)
    for item in _failed_checks(report):
        print(f"  - [{item.get('id')}] {item.get('detail')}", flush=True)
    if detail:
        print(f"Primary failure:\n{detail}", flush=True)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    raise TypeError(f"expected bool, got {type(value).__name__}: {value!r}")


def _trigger_bool(trigger: dict[str, Any], key: str, *, default: bool) -> bool:
    if key not in trigger:
        return default
    return _as_bool(trigger[key])


def case_expectations_schema_error(
    mode: str, expectations: dict[str, Any]
) -> str | None:
    if mode != "live":
        return f"unsupported outcome mode {mode!r}; only live E2E is supported"
    low_risk = _is_low_risk_automerge_case(expectations)
    required = (
        _LIVE_LOW_RISK_EXPECTATION_KEYS if low_risk else _LIVE_REQUIRED_EXPECTATION_KEYS
    )
    # Reject mixed / typo maps: require exact key set for the case mode.
    if set(expectations.keys()) != set(required):
        return (
            "live expectations key set mismatch for "
            f"{'low-risk-automerge' if low_risk else 'empty-risk'} case: "
            f"got {sorted(expectations)} expected {list(required)}"
        )
    for key in required:
        try:
            _as_bool(expectations[key])
        except TypeError as exc:
            return f"live expectation {key!r} must be bool ({exc})"
    return None


def case_trigger_schema_error(
    trigger: dict[str, Any], *, low_risk: bool = False
) -> str | None:
    required = (
        _LIVE_LOW_RISK_TRIGGER_BOOL_KEYS
        if low_risk
        else _LIVE_REQUIRED_TRIGGER_BOOL_KEYS
    )
    if set(trigger.keys()) != set(required):
        return (
            "live trigger key set mismatch for "
            f"{'low-risk-automerge' if low_risk else 'empty-risk'} case: "
            f"got {sorted(trigger)} expected {list(required)}"
        )
    for key in required:
        try:
            _as_bool(trigger[key])
        except TypeError as exc:
            return f"live trigger {key!r} must be bool ({exc})"
    if trigger["require_allowed_pr_author"] is not True:
        return "live trigger 'require_allowed_pr_author' must be true"
    return None


def evaluate_outcome(
    outcome: dict[str, Any],
    *,
    case_expectations: dict[str, Any] | None = None,
    case_trigger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    workflow_id = str(outcome.get("workflow_id") or "")
    case_id = str(outcome.get("case_id") or "unknown")
    mode = str(outcome.get("mode") or "")
    layer = str(outcome.get("layer") or "e2e")
    checks: list[dict[str, Any]] = []

    if outcome.get("blocked"):
        block_reason = str(outcome.get("block_reason") or "blocked")
        _check(checks, "not_blocked", False, block_reason)
        return {
            "workflow_id": workflow_id,
            "case_id": case_id,
            "layer": layer,
            "mode": mode,
            "pass": False,
            "skipped": False,
            "run_url": outcome.get("run_url"),
            "block_reason": block_reason,
            "checks": checks,
            "agent_invoked": bool(outcome.get("agent_invoked")),
            "notes": ["Harness set blocked=true; resolve block_reason, then re-run."],
        }

    expectations: dict[str, Any] = {}
    if not isinstance(case_expectations, dict) or not case_expectations:
        _check(
            checks,
            "case_expectations",
            False,
            (
                "non-empty checked-in case expectations are required "
                "(do not trust outcome.expectations or empty mappings)"
            ),
        )
    else:
        schema_error = case_expectations_schema_error(mode, case_expectations)
        if schema_error is not None:
            _check(checks, "case_expectations", False, schema_error)
        else:
            expectations = case_expectations

    low_risk = (
        _is_low_risk_automerge_case(expectations)
        if expectations
        else (
            isinstance(case_trigger, dict)
            and "force_stacked_policy_base" in case_trigger
        )
    )

    trigger: dict[str, Any] = {}
    if not isinstance(case_trigger, dict) or not case_trigger:
        _check(
            checks,
            "case_trigger",
            False,
            (
                "non-empty checked-in case trigger is required "
                "(do not trust outcome.trigger or empty mappings)"
            ),
        )
    else:
        trigger_error = case_trigger_schema_error(case_trigger, low_risk=low_risk)
        if trigger_error is not None:
            _check(checks, "case_trigger", False, trigger_error)
        else:
            trigger = case_trigger

    _check(
        checks,
        "workflow_id",
        workflow_id == WORKFLOW_ID,
        f"workflow_id={workflow_id!r}",
    )
    _check(
        checks,
        "no_free_text_golden",
        "golden_free_text" not in outcome and "agent_prose" not in outcome,
        "outcome has no free-text golden fields",
    )

    if mode != "live":
        _check(
            checks,
            "mode_live_only",
            False,
            f"unsupported outcome mode {mode!r}; only live E2E is supported",
        )
        return {
            "workflow_id": workflow_id,
            "case_id": case_id,
            "layer": layer,
            "mode": mode,
            "pass": False,
            "skipped": False,
            "run_url": outcome.get("run_url"),
            "checks": checks,
            "agent_invoked": bool(outcome.get("agent_invoked")),
            "notes": ["Only live E2E outcomes are supported."],
        }

    if low_risk and expectations:
        return _evaluate_live_low_risk(
            outcome, expectations, trigger, checks, workflow_id, case_id, layer, mode
        )
    return _evaluate_live(
        outcome, expectations, trigger, checks, workflow_id, case_id, layer, mode
    )


def _evaluate_live_low_risk(
    outcome: dict[str, Any],
    expectations: dict[str, Any],
    trigger: dict[str, Any],
    checks: list[dict[str, Any]],
    workflow_id: str,
    case_id: str,
    layer: str,
    mode: str,
) -> dict[str, Any]:
    """Oracle for stacked-base low-risk + Automerge merge."""
    path_gates = outcome.get("path_gates") or {}
    prc = outcome.get("pr_risk_classifier") or {}
    comment = outcome.get("pr_risk_classifier_comment")
    labels = outcome.get("labels") or {}
    automerge = outcome.get("automerge") or {}
    raw_fixture = outcome.get("fixture")
    fixture: dict[str, Any] = raw_fixture if isinstance(raw_fixture, dict) else {}

    _check(checks, "layer_e2e", layer == "e2e", f"layer={layer!r}")

    trigger_flags: dict[str, bool] = {}
    trigger_ok = bool(trigger)
    try:
        for key in _LIVE_LOW_RISK_TRIGGER_BOOL_KEYS:
            trigger_flags[key] = _trigger_bool(trigger, key, default=False)
        trigger_ok = trigger_ok and all(trigger_flags.values())
        _check(checks, "case_trigger_enforced", trigger_ok, f"{trigger_flags}")
    except TypeError as exc:
        trigger_ok = False
        _check(checks, "case_trigger_enforced", False, str(exc))

    pr_number = outcome.get("pr_number")
    fixture_pr = fixture.get("pr_number")
    branch = str(fixture.get("branch") or "")
    base_branch = str(fixture.get("base_branch") or "")
    pr_head = str(outcome.get("pr_head_branch") or "")
    pr_base = str(outcome.get("pr_base_branch") or "")
    label = str(fixture.get("label") or "")
    pr_ok = isinstance(pr_number, int) and pr_number > 0 and fixture_pr == pr_number
    branch_ok = (
        branch.startswith(CANONICAL_LOW_FIXTURE_BRANCH_PREFIX)
        and pr_head.startswith(CANONICAL_LOW_FIXTURE_BRANCH_PREFIX)
        and pr_head == branch
    )
    base_ok = (
        base_branch.startswith(CANONICAL_LOW_BASE_BRANCH_PREFIX)
        and pr_base == base_branch
    )
    label_ok = label == CANONICAL_LOW_FIXTURE_LABEL
    defs_seeded = fixture.get("risk_defs_seeded") is True
    defs_absent = fixture.get("risk_defs_absent") is False
    _check(
        checks,
        "fixture_identity",
        pr_ok and branch_ok and base_ok and label_ok and defs_seeded and defs_absent,
        (
            f"pr_number={pr_number!r} fixture_pr={fixture_pr!r} "
            f"branch={branch!r} pr_head_branch={pr_head!r} "
            f"base_branch={base_branch!r} pr_base_branch={pr_base!r} "
            f"label={label!r} risk_defs_seeded={fixture.get('risk_defs_seeded')!r} "
            f"risk_defs_absent={fixture.get('risk_defs_absent')!r}"
        ),
    )

    if not expectations:
        return _report(outcome, checks, workflow_id, case_id, layer, mode)

    try:
        expected = _as_bool(expectations["dashboard_enabled"])
        actual = _as_bool(path_gates.get("dashboard_enabled"))
        _check(
            checks,
            "dashboard_enabled",
            actual == expected,
            f"expected={expected} actual={actual}",
        )
    except TypeError as exc:
        _check(checks, "dashboard_enabled", False, str(exc))

    pr_author = str(outcome.get("pr_author") or "")
    _check(
        checks,
        "author_allowed",
        pr_author == CANONICAL_ALLOWED_PR_AUTHOR,
        f"pr_author={pr_author!r} canonical={CANONICAL_ALLOWED_PR_AUTHOR!r}",
    )

    try:
        expected = _as_bool(expectations["model_job_executed"])
        executed = _as_bool(prc.get("model_job_executed"))
        model_name = str(prc.get("model_matched_job_name") or "")
        model_conclusion = prc.get("model_job_conclusion")
        reconcile = prc.get("reconcile_job_conclusion")
        reconcile_name = str(prc.get("reconcile_matched_job_name") or "")
        leaf_ok = model_name.lower().endswith(CANONICAL_MODEL_JOB_SUFFIX.lower())
        reconcile_ok = reconcile_name.lower().endswith(
            CANONICAL_RECONCILE_JOB_SUFFIX.lower()
        )
        ok = (
            expected
            and executed
            and leaf_ok
            and model_conclusion == "success"
            and reconcile == "success"
            and reconcile_ok
        )
        _check(
            checks,
            "model_job_executed",
            ok,
            (
                f"expected={expected} model_job_executed={executed} "
                f"model_job_conclusion={model_conclusion!r} "
                f"model_matched_job_name={model_name!r} "
                f"reconcile_job_conclusion={reconcile!r} "
                f"reconcile_matched_job_name={reconcile_name!r}"
            ),
        )
    except TypeError as exc:
        _check(checks, "model_job_executed", False, str(exc))

    try:
        expected = _as_bool(expectations["low_risk_comment"])
        comment_obj: dict[str, Any] = comment if isinstance(comment, dict) else {}
        present = bool(comment_obj.get("id"))
        raw_markers = comment_obj.get("markers_present")
        markers = raw_markers if isinstance(raw_markers, dict) else {}
        markers_ok = (
            markers.get(CANONICAL_VERDICT_MARKER) is True
            and markers.get(CANONICAL_VERDICT_END_MARKER) is True
            and markers.get(CANONICAL_HIGHEST_DEFAULT_MARKER) is not True
        )
        risk = comment_obj.get("verdict_risk")
        eligible = comment_obj.get("label_eligible")
        user_raw = comment_obj.get("user")
        user = user_raw.strip().lower() if isinstance(user_raw, str) else ""
        publisher_ok = user in {
            actor.lower() for actor in CANONICAL_VERDICT_COMMENT_ACTORS
        }
        ok = (
            expected
            and present
            and markers_ok
            and publisher_ok
            and risk == CANONICAL_LOW_VERDICT_RISK
            and eligible is True
        )
        _check(
            checks,
            "low_risk_comment",
            ok,
            (
                f"expected={expected} present={present} markers_ok={markers_ok} "
                f"publisher_ok={publisher_ok} user={user_raw!r} "
                f"verdict_risk={risk!r} label_eligible={eligible!r}"
            ),
        )
    except TypeError as exc:
        _check(checks, "low_risk_comment", False, str(exc))

    try:
        expected = _as_bool(expectations["trigger_label_applied"])
        observed = labels.get("observed") if isinstance(labels, dict) else None
        if not isinstance(observed, list) or not all(
            isinstance(item, str) for item in observed
        ):
            _check(
                checks,
                "trigger_label_applied",
                False,
                f"labels.observed must be a list of strings, got {observed!r}",
            )
        else:
            present = CANONICAL_MERGE_READY_LABEL in observed
            _check(
                checks,
                "trigger_label_applied",
                present == expected and label in observed,
                (
                    f"expected={expected} merge_ready_present={present} "
                    f"observed={observed!r}"
                ),
            )
    except TypeError as exc:
        _check(checks, "trigger_label_applied", False, str(exc))

    try:
        expected = _as_bool(expectations["automerge_merged"])
        am_obj: dict[str, Any] = automerge if isinstance(automerge, dict) else {}
        merged = am_obj.get("merged") is True
        job_executed = am_obj.get("job_executed") is True
        matched = str(am_obj.get("matched_job_name") or "")
        conclusion = am_obj.get("job_conclusion")
        leaf_ok = matched.lower().endswith(
            CANONICAL_AUTOMERGE_MERGE_LEAF_SUFFIX.lower()
        )
        ok = (
            expected and merged and job_executed and leaf_ok and conclusion == "success"
        )
        _check(
            checks,
            "automerge_merged",
            ok,
            (
                f"expected={expected} merged={am_obj.get('merged')!r} "
                f"job_executed={am_obj.get('job_executed')!r} "
                f"job_conclusion={conclusion!r} matched_job_name={matched!r}"
            ),
        )
    except TypeError as exc:
        _check(checks, "automerge_merged", False, str(exc))

    if pr_number is not None or fixture_pr is not None:
        cleanup_error = fixture.get("cleanup_error")
        cleaned = (
            fixture.get("cleaned_up") is True
            and fixture.get("head_absent") is True
            and fixture.get("base_absent") is True
        )
        _check(
            checks,
            "fixture_cleaned_up",
            cleaned and not cleanup_error,
            (
                f"cleaned_up={fixture.get('cleaned_up')!r} "
                f"head_absent={fixture.get('head_absent')!r} "
                f"base_absent={fixture.get('base_absent')!r} "
                f"cleanup_error={cleanup_error!r}"
            ),
        )
    else:
        _check(
            checks,
            "fixture_cleaned_up",
            False,
            "no fixture PR evidence (pr_number missing); cannot assert cleanup",
        )

    return _report(outcome, checks, workflow_id, case_id, layer, mode)


def _evaluate_live(
    outcome: dict[str, Any],
    expectations: dict[str, Any],
    trigger: dict[str, Any],
    checks: list[dict[str, Any]],
    workflow_id: str,
    case_id: str,
    layer: str,
    mode: str,
) -> dict[str, Any]:
    path_gates = outcome.get("path_gates") or {}
    prc = outcome.get("pr_risk_classifier") or {}
    comment = outcome.get("pr_risk_classifier_comment")
    labels = outcome.get("labels") or {}
    raw_fixture = outcome.get("fixture")
    fixture: dict[str, Any] = raw_fixture if isinstance(raw_fixture, dict) else {}

    _check(checks, "layer_e2e", layer == "e2e", f"layer={layer!r}")

    # Fail closed: every required-true live flag must be true in checked-in case.
    trigger_flags: dict[str, bool] = {}
    trigger_ok = bool(trigger)
    try:
        for key in _LIVE_REQUIRED_TRIGGER_BOOL_KEYS:
            trigger_flags[key] = _trigger_bool(trigger, key, default=False)
        trigger_ok = trigger_ok and all(trigger_flags.values())
        _check(checks, "case_trigger_enforced", trigger_ok, f"{trigger_flags}")
    except TypeError as exc:
        trigger_ok = False
        _check(checks, "case_trigger_enforced", False, str(exc))

    pr_number = outcome.get("pr_number")
    fixture_pr = fixture.get("pr_number")
    branch = str(fixture.get("branch") or "")
    pr_head = str(outcome.get("pr_head_branch") or "")
    label = str(fixture.get("label") or "")
    pr_ok = isinstance(pr_number, int) and pr_number > 0 and fixture_pr == pr_number
    # Event guards use the observed head ref, not only producer fixture.branch.
    branch_ok = (
        branch.startswith(CANONICAL_FIXTURE_BRANCH_PREFIX)
        and pr_head.startswith(CANONICAL_FIXTURE_BRANCH_PREFIX)
        and pr_head == branch
    )
    label_ok = label == CANONICAL_FIXTURE_LABEL
    defs_absent = fixture.get("risk_defs_absent") is True
    _check(
        checks,
        "fixture_identity",
        pr_ok and branch_ok and label_ok and defs_absent,
        (
            f"pr_number={pr_number!r} fixture_pr={fixture_pr!r} "
            f"branch={branch!r} pr_head_branch={pr_head!r} label={label!r} "
            f"risk_defs_absent={fixture.get('risk_defs_absent')!r}"
        ),
    )

    if not expectations:
        return _report(outcome, checks, workflow_id, case_id, layer, mode)

    try:
        expected = _as_bool(expectations["dashboard_enabled"])
        actual = _as_bool(path_gates.get("dashboard_enabled"))
        _check(
            checks,
            "dashboard_enabled",
            actual == expected,
            f"expected={expected} actual={actual}",
        )
    except TypeError as exc:
        _check(checks, "dashboard_enabled", False, str(exc))

    # Do not trust path_gates.author_matches_allowed alone.
    pr_author = str(outcome.get("pr_author") or "")
    _check(
        checks,
        "author_allowed",
        pr_author == CANONICAL_ALLOWED_PR_AUTHOR,
        f"pr_author={pr_author!r} canonical={CANONICAL_ALLOWED_PR_AUTHOR!r}",
    )

    try:
        expected = _as_bool(expectations["highest_risk_job_executed"])
        actual = _as_bool(prc.get("job_executed"))
        conclusion = prc.get("job_conclusion")
        matched = str(prc.get("matched_job_name") or "")
        reconcile = prc.get("reconcile_job_conclusion")
        reconcile_name = str(prc.get("reconcile_matched_job_name") or "")
        leaf_ok = (not expected) or (
            matched.lower().endswith(CANONICAL_HIGHEST_RISK_JOB_SUFFIX.lower())
            and reconcile_name.lower().endswith(CANONICAL_RECONCILE_JOB_SUFFIX.lower())
            and reconcile == "success"
        )
        named_ok = actual and conclusion == "success"
        _check(
            checks,
            "highest_risk_job_executed",
            named_ok == expected and leaf_ok,
            (
                f"expected={expected} job_executed={actual} "
                f"job_conclusion={conclusion!r} matched_job_name={matched!r} "
                f"reconcile_job_conclusion={reconcile!r} "
                f"reconcile_matched_job_name={reconcile_name!r}"
            ),
        )
    except TypeError as exc:
        _check(checks, "highest_risk_job_executed", False, str(exc))

    try:
        expected = _as_bool(expectations["model_job_skipped"])
        executed = _as_bool(prc.get("model_job_executed"))
        model_name = str(prc.get("model_matched_job_name") or "")
        model_conclusion = prc.get("model_job_conclusion")
        name_l = model_name.lower()
        leaf_ok = name_l.endswith(CANONICAL_MODEL_JOB_SUFFIX.lower())
        call_ok = name_l.endswith(
            CANONICAL_MODEL_CALL_SUFFIX.lower()
        ) and not name_l.endswith(CANONICAL_MODEL_JOB_SUFFIX.lower())
        # Skip path: unexpanded reusable caller or skipped conclusion leaf.
        # Executed path: require the conclusion leaf with a non-skipped result.
        if expected:
            named_ok = leaf_ok or call_ok
            skip_ok = named_ok and not executed and model_conclusion == "skipped"
        else:
            skip_ok = (
                leaf_ok
                and executed
                and model_conclusion
                not in (
                    None,
                    "",
                    "skipped",
                )
            )
        _check(
            checks,
            "model_job_skipped",
            skip_ok,
            (
                f"expected_skipped={expected} model_job_executed={executed} "
                f"model_job_conclusion={model_conclusion!r} "
                f"model_matched_job_name={model_name!r}"
            ),
        )
    except TypeError as exc:
        _check(checks, "model_job_skipped", False, str(exc))

    try:
        expected = _as_bool(expectations["highest_risk_comment"])
        comment_obj: dict[str, Any] = comment if isinstance(comment, dict) else {}
        present = bool(comment_obj.get("id"))
        detail = f"expected={expected} present={present}"
        ok = present == expected
        if expected:
            raw_markers = comment_obj.get("markers_present")
            markers = raw_markers if isinstance(raw_markers, dict) else {}
            markers_ok = (
                markers.get(CANONICAL_HIGHEST_DEFAULT_MARKER) is True
                and markers.get(CANONICAL_VERDICT_MARKER) is True
                and markers.get(CANONICAL_VERDICT_END_MARKER) is True
            )
            risk = comment_obj.get("verdict_risk")
            eligible = comment_obj.get("label_eligible")
            user_raw = comment_obj.get("user")
            user = user_raw.strip().lower() if isinstance(user_raw, str) else ""
            publisher_ok = user in {
                actor.lower() for actor in CANONICAL_VERDICT_COMMENT_ACTORS
            }
            ok = (
                ok
                and markers_ok
                and publisher_ok
                and risk == CANONICAL_VERDICT_RISK
                and eligible is False
            )
            detail += (
                f" markers_ok={markers_ok} publisher_ok={publisher_ok} "
                f"user={user_raw!r} verdict_risk={risk!r} "
                f"label_eligible={eligible!r}"
            )
        _check(checks, "highest_risk_comment", ok, detail)
    except TypeError as exc:
        _check(checks, "highest_risk_comment", False, str(exc))

    try:
        expected = _as_bool(expectations["no_trigger_label_applied"])
        observed = labels.get("observed") if isinstance(labels, dict) else None
        if not isinstance(observed, list) or not all(
            isinstance(item, str) for item in observed
        ):
            _check(
                checks,
                "no_trigger_label_applied",
                False,
                f"labels.observed must be a list of strings, got {observed!r}",
            )
        else:
            # Recompute from observed labels; never trust a producer-derived list.
            applied = [n for n in observed if n in CANONICAL_FORBIDDEN_TRIGGER_LABELS]
            _check(
                checks,
                "no_trigger_label_applied",
                (not applied) == expected and label in observed,
                f"expected_none={expected} applied={applied!r} observed={observed!r}",
            )
    except TypeError as exc:
        _check(checks, "no_trigger_label_applied", False, str(exc))

    if pr_number is not None or fixture_pr is not None:
        cleanup_error = fixture.get("cleanup_error")
        # Require side-effect evidence, not only the producer cleaned_up flag.
        cleaned = (
            fixture.get("cleaned_up") is True
            and fixture.get("pr_closed") is True
            and fixture.get("branch_absent") is True
        )
        _check(
            checks,
            "fixture_cleaned_up",
            cleaned and not cleanup_error,
            (
                f"cleaned_up={fixture.get('cleaned_up')!r} "
                f"pr_closed={fixture.get('pr_closed')!r} "
                f"branch_absent={fixture.get('branch_absent')!r} "
                f"cleanup_error={cleanup_error!r}"
            ),
        )
    else:
        _check(
            checks,
            "fixture_cleaned_up",
            False,
            "no fixture PR evidence (pr_number missing); cannot assert cleanup",
        )

    return _report(outcome, checks, workflow_id, case_id, layer, mode)


def _report(
    outcome: dict[str, Any],
    checks: list[dict[str, Any]],
    workflow_id: str,
    case_id: str,
    layer: str,
    mode: str,
) -> dict[str, Any]:
    return {
        "workflow_id": workflow_id,
        "case_id": case_id,
        "layer": layer,
        "mode": mode,
        "pass": all(item["pass"] for item in checks),
        "skipped": False,
        "run_url": outcome.get("run_url"),
        "checks": checks,
        "agent_invoked": bool(outcome.get("agent_invoked")),
        "notes": [
            (
                "Oracle asserts side effects only (named leaves, verdict markers, "
                "labels, cleanup); not classifier prose; not automerge."
            ),
        ],
    }


def _summary_from_report(report: dict[str, Any]) -> dict[str, Any]:
    failed = _failed_checks(report)
    return {
        "pass": bool(report.get("pass")),
        "run_url": report.get("run_url"),
        "workflow_id": report.get("workflow_id"),
        "layer": report.get("layer"),
        "mode": report.get("mode"),
        "case_id": report.get("case_id"),
        "agent_invoked": report.get("agent_invoked"),
        "block_reason": report.get("block_reason"),
        "failure_detail": _primary_failure_detail(report),
        "failed_checks": [
            {"id": item.get("id"), "detail": item.get("detail")} for item in failed
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Oracle for obs:pr-risk-classifier live E2E."
    )
    parser.add_argument("--outcome-path", type=Path, required=True)
    parser.add_argument("--report-path", type=Path, required=True)
    parser.add_argument("--summary-path", type=Path, required=True)
    parser.add_argument(
        "--testdata-root",
        type=Path,
        default=Path("testdata/agentic/pr-risk-classifier"),
    )
    parser.add_argument("--expected-case-id", required=True)
    args = parser.parse_args(argv)

    if not args.outcome_path.is_file():
        print(f"Missing outcome file: {args.outcome_path}", file=sys.stderr)
        return 2
    outcome = _load_json(args.outcome_path)
    if not isinstance(outcome, dict):
        print(f"Outcome must be a JSON object: {args.outcome_path}", file=sys.stderr)
        return 2

    expected_case_id = str(args.expected_case_id).strip()
    if not expected_case_id:
        print("--expected-case-id must be a non-empty string", file=sys.stderr)
        return 2
    outcome_case_id = str(outcome.get("case_id") or "")
    if outcome_case_id != expected_case_id:
        print(
            f"Outcome case_id {outcome_case_id!r} does not match "
            f"--expected-case-id {expected_case_id!r}",
            file=sys.stderr,
        )
        return 2

    case_path = args.testdata_root / "cases" / expected_case_id / "case.json"
    if not case_path.is_file():
        print(f"Missing case.json: {case_path}", file=sys.stderr)
        return 2
    case = _load_json(case_path)
    case_expectations = case.get("expectations")
    case_trigger = case.get("trigger")
    report = evaluate_outcome(
        outcome,
        case_expectations=case_expectations
        if isinstance(case_expectations, dict)
        else None,
        case_trigger=case_trigger if isinstance(case_trigger, dict) else None,
    )
    summary = _summary_from_report(report)

    args.report_path.parent.mkdir(parents=True, exist_ok=True)
    args.summary_path.parent.mkdir(parents=True, exist_ok=True)
    args.report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    args.summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    if not report.get("pass"):
        _emit_oracle_failure_logs(report)
        return 1
    print(f"Oracle pass for case {expected_case_id}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
