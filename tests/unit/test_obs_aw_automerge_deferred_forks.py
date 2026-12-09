"""Workflow-contract: schedule lane completes policy-eligible fork PRs."""

from __future__ import annotations

import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "obs-aw-automerge-deferred.yml"


def _load_workflow() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{WORKFLOW}: expected mapping root"
    jobs = data.get("jobs")
    assert isinstance(jobs, dict), f"{WORKFLOW}: missing jobs"
    return jobs


def test_deferred_validate_prefers_vault_token() -> None:
    jobs = _load_workflow()
    merge = jobs["merge"]
    steps = merge.get("steps") or []
    gates = next(s for s in steps if s.get("id") == "gates")
    assert gates.get("with", {}).get("github-token") == (
        "${{ steps.create-token-explicit.outputs.token || github.token }}"
    )


def test_deferred_fork_approve_step_gated_on_kind() -> None:
    jobs = _load_workflow()
    merge = jobs["merge"]
    steps = merge.get("steps") or []
    fork_approve = next(s for s in steps if s.get("id") == "fork-approve")
    step_if = " ".join(str(fork_approve.get("if") or "").split())
    assert "matrix.kind == 'fork'" in step_if
    run = fork_approve.get("run") or ""
    assert "automerge_ensure_non_author_approve" in run
    assert "automerge_assert_pr_has_approved_review" in run


def test_deferred_merge_requires_fork_approve_success() -> None:
    jobs = _load_workflow()
    merge = jobs["merge"]
    steps = merge.get("steps") or []
    merge_step = next(
        s for s in steps if str(s.get("name") or "").startswith("Squash-merge")
    )
    step_if = " ".join(str(merge_step.get("if") or "").split())
    assert "matrix.kind != 'fork' || steps.fork-approve.outcome == 'success'" in step_if


def test_deferred_sparse_checkout_includes_assert_and_discover() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "scripts/obs/discover_armed_automerge_prs.sh" in text
    assert "scripts/obs/assert_automerge_approved_review.sh" in text
    assert "automerge_ensure_non_author_approve" in text
